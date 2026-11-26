"""Command handler registry and the built-in handlers.

A handler gets a ``CommandContext`` whose ``conn`` is inside the command's transaction (its writes
commit together with ``status = 'done'``) and returns a JSON-able mapping stored in
``command.result``. Raise ``CommandError`` for permanent failures (no retry); any other exception
is retried up to the worker's ``max_attempts``.

Other packages plug in with::

    from bizhack.commands import register_handler, register_campaign_runner

    register_campaign_runner(run_campaign)            # called by campaign.start / campaign.resume
    register_handler("campaign.compile", compile_cmd)  # replaces the built-in placeholder

The campaign runner is called after the status change has committed. It should return quickly
(enqueue Procrastinate jobs); with ``background=True`` the worker runs it as an asyncio task and
records its outcome in ``command.result.runner`` when it finishes.
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from bizhack.commands.outbox import COMMAND_KINDS, AConn, Command

type HandlerResult = Mapping[str, Any] | None
type Handler = Callable[[CommandContext], Awaitable[HandlerResult] | HandlerResult]

# campaign_org status an org returns to when re-run from a stage (org.rerun_stage payload.stage).
RERUN_STAGE_STATUS = {
    "crawl": "released",
    "prefilter": "fetched",
    "qualify": "prefiltered",
    "social": "social_pending",
    "people": "people_pending",
    "email": "email_pending",
}
STARTABLE = ("draft", "approved", "paused", "budget_blocked", "exhausted", "running")
PAUSABLE = ("approved", "running", "budget_blocked", "exhausted")


class CommandError(Exception):
    """Permanent command failure (invalid transition, unknown campaign...): never retried."""


@dataclass(slots=True)
class CommandContext:
    command: Command
    conn: AConn
    # Callables run after the handler's transaction commits (see run_campaign_hook).
    after_commit: list[Callable[[], Awaitable[HandlerResult]]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CampaignRunner:
    fn: Handler
    background: bool = False


_handlers: dict[str, Handler] = {}
_runner: CampaignRunner | None = None


def register_handler(kind: str, fn: Handler) -> Handler:
    """Install ``fn`` for ``kind`` (replacing the built-in). Returns ``fn`` (decorator-friendly)."""
    if kind not in COMMAND_KINDS:
        raise ValueError(f"unknown command kind {kind!r}")
    _handlers[kind] = fn
    return fn


def handler(kind: str) -> Callable[[Handler], Handler]:
    """Decorator form of ``register_handler``."""
    return lambda fn: register_handler(kind, fn)


def register_campaign_runner(fn: Handler | None, *, background: bool = False) -> None:
    """Set (or clear with None) the hook that runs a campaign; see the module docstring."""
    global _runner
    _runner = CampaignRunner(fn, background) if fn is not None else None


def campaign_runner() -> CampaignRunner | None:
    return _runner


def get_handler(kind: str) -> Handler:
    found = _handlers.get(kind) or BUILTIN_HANDLERS.get(kind)
    if found is None:
        raise CommandError(f"no handler for command kind {kind!r}")
    return found


def reset_registry() -> None:
    """Drop registered handlers and the runner (tests)."""
    global _runner
    _handlers.clear()
    _runner = None


async def call_handler(fn: Handler, ctx: CommandContext) -> dict[str, Any]:
    out = fn(ctx)
    if inspect.isawaitable(out):
        out = await out
    return dict(out or {})


# --------------------------------------------------------------------------------------- helpers


async def _campaign(ctx: CommandContext, *, lock: bool = True) -> tuple[str, float, float]:
    """(status, budget_usd, spend_usd) of the command's campaign, row-locked."""
    cid = ctx.command.campaign_id
    if cid is None:
        raise CommandError(f"{ctx.command.kind} needs campaign_id")
    cur = await ctx.conn.execute(
        f"select status, budget_usd from campaign where id = %s{' for update' if lock else ''}", (cid,)
    )
    row = await cur.fetchone()
    if row is None:
        raise CommandError(f"campaign {cid} not found")
    cur = await ctx.conn.execute(
        "select coalesce(sum(coalesce(actual_usd, est_usd)), 0) from provider_call where campaign_id = %s",
        (cid,),
    )
    spend = await cur.fetchone()
    return row[0], float(row[1]), float(spend[0] if spend else 0)


async def _set_status(ctx: CommandContext, status: str) -> None:
    await ctx.conn.execute("update campaign set status = %s where id = %s", (status, ctx.command.campaign_id))


def run_campaign_hook(ctx: CommandContext, result: dict[str, Any]) -> dict[str, Any]:
    """Schedule the registered campaign runner after commit, or note that none is registered."""
    runner = _runner
    if runner is None:
        result["note"] = "no runner registered"
        return result

    async def _run() -> HandlerResult:
        return await call_handler(runner.fn, ctx)

    ctx.after_commit.append(_run)
    result["runner"] = "background" if runner.background else "called"
    return result


# --------------------------------------------------------------------------------------- built-ins


async def start_campaign(ctx: CommandContext) -> dict[str, Any]:
    status, budget, spend = await _campaign(ctx)
    if status not in STARTABLE:
        raise CommandError(f"cannot start a campaign in status {status!r}")
    if budget <= spend:
        raise CommandError(
            f"budget exhausted (spent {spend:.2f} of {budget:.2f} USD): raise budget_usd first"
        )
    if status != "running":
        await _set_status(ctx, "running")
    return run_campaign_hook(ctx, {"status": "running", "previous_status": status})


async def pause_campaign(ctx: CommandContext) -> dict[str, Any]:
    status, _, _ = await _campaign(ctx)
    if status == "paused":
        return {"status": "paused", "changed": False}
    if status not in PAUSABLE:
        raise CommandError(f"cannot pause a campaign in status {status!r}")
    await _set_status(ctx, "paused")
    return {"status": "paused", "previous_status": status, "changed": True}


async def resume_campaign(ctx: CommandContext) -> dict[str, Any]:
    status, budget, spend = await _campaign(ctx)
    if status not in ("paused", "budget_blocked", "running"):
        raise CommandError(f"cannot resume a campaign in status {status!r}")
    if budget <= spend:
        raise CommandError(
            f"budget exhausted (spent {spend:.2f} of {budget:.2f} USD): raise budget_usd first"
        )
    if status != "running":
        await _set_status(ctx, "running")
    return run_campaign_hook(ctx, {"status": "running", "previous_status": status})


async def cancel_campaign(ctx: CommandContext) -> dict[str, Any]:
    status, _, _ = await _campaign(ctx)
    if status != "done":
        await _set_status(ctx, "done")
    cur = await ctx.conn.execute(
        """
        update command set status = 'failed', error = 'campaign cancelled', finished_at = now()
        where campaign_id = %s and status = 'pending' and id <> %s
        """,
        (ctx.command.campaign_id, ctx.command.id),
    )
    return {
        "status": "done",
        "cancelled": True,
        "previous_status": status,
        "pending_commands_cancelled": cur.rowcount,
    }


async def release_batch(ctx: CommandContext) -> dict[str, Any]:
    """PLAN.md S4 manual "release N": the N best candidates by priority become ``released``."""
    status, _, _ = await _campaign(ctx, lock=False)
    try:
        n = int(ctx.command.payload.get("n", 0))
    except (TypeError, ValueError) as exc:
        raise CommandError("campaign.release needs payload.n (positive integer)") from exc
    if n <= 0:
        raise CommandError("campaign.release needs payload.n (positive integer)")
    cur = await ctx.conn.execute(
        """
        update campaign_org set status = 'released', released_at = now()
        where id in (
          select id from campaign_org
          where campaign_id = %s and status = 'candidate'
          order by priority desc, created_at, id
          limit %s
          for update skip locked
        )
        """,
        (ctx.command.campaign_id, n),
    )
    result: dict[str, Any] = {"released": cur.rowcount, "requested": n}
    if status != "running":
        result["note"] = f"campaign is {status}; released orgs are processed when it runs"
    return result


async def rerun_org_stage(ctx: CommandContext) -> dict[str, Any]:
    cmd = ctx.command
    stage = str(cmd.payload.get("stage") or "qualify")
    target = RERUN_STAGE_STATUS.get(stage)
    if target is None:
        raise CommandError(f"unknown stage {stage!r} (one of {', '.join(RERUN_STAGE_STATUS)})")
    status, _, _ = await _campaign(ctx, lock=False)
    clear_verdict = stage in ("crawl", "prefilter", "qualify")
    cur = await ctx.conn.execute(
        f"""
        update campaign_org
        set status = %s, attempts = 0, last_error_class = null, recheck_at = null,
            released_at = coalesce(released_at, now()){", verdict_id = null" if clear_verdict else ""}
        where campaign_id = %s and org_id = %s
        """,
        (target, cmd.campaign_id, cmd.org_id),
    )
    if cur.rowcount == 0:
        raise CommandError(f"org {cmd.org_id} is not part of campaign {cmd.campaign_id}")
    result: dict[str, Any] = {"stage": stage, "status": target}
    if status != "running":
        result["note"] = f"campaign is {status}; the org re-runs when it runs"
    return result


async def compile_placeholder(ctx: CommandContext) -> dict[str, Any]:
    await _campaign(ctx, lock=False)
    return {"note": "no handler registered for campaign.compile"}


BUILTIN_HANDLERS: dict[str, Handler] = {
    "campaign.start": start_campaign,
    "campaign.pause": pause_campaign,
    "campaign.resume": resume_campaign,
    "campaign.cancel": cancel_campaign,
    "campaign.release": release_batch,
    "campaign.compile": compile_placeholder,
    "org.rerun_stage": rerun_org_stage,
}
assert set(BUILTIN_HANDLERS) == set(COMMAND_KINDS)
