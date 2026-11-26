"""Command-worker plugin: the console's campaign.start / campaign.resume run the campaign pipeline and
campaign.compile compiles the spec.

``bizhack worker commands`` imports this module (DEFAULT_PLUGIN_MODULES), which registers:

- the campaign runner (background task, so the worker keeps consuming pause / cancel commands while
  the campaign runs; the runner stops between stages when the campaign is paused or cancelled);
- the campaign.compile handler (compile_campaign_spec inside the command's transaction).

Command payload options (all optional): start/resume ``{"limit": N, "batch_size": N,
"llm_extra_terms": bool, "recompile": bool, "rediscover": bool, "social": bool,
"verify_emails": bool}``; compile ``{"areas": [...], "max_places": N, "llm_extra_terms": bool}``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager
from typing import Any

import structlog

from bizhack.campaign.runner import RunConfig, run_campaign
from bizhack.campaign.runtime import Runtime, open_runtime
from bizhack.commands import CommandContext, CommandError, register_campaign_runner, register_handler
from bizhack.compile import compile_campaign_spec

log = structlog.get_logger("bizhack.campaign")

type RuntimeFactory = Callable[[], AbstractAsyncContextManager[Runtime]]
type ConfigHook = Callable[[RunConfig], RunConfig]

_runtime_factory: RuntimeFactory = open_runtime
_config_hook: ConfigHook | None = None

_BOOL_OPTIONS = ("llm_extra_terms", "recompile", "rediscover", "social", "verify_emails")
_INT_OPTIONS = ("limit", "batch_size", "max_rounds")


def set_runtime_factory(factory: RuntimeFactory | None, config_hook: ConfigHook | None = None) -> None:
    """Replace how the runner gets its pool + gateway (tests inject mocked providers); None resets."""
    global _runtime_factory, _config_hook
    _runtime_factory = factory or open_runtime
    _config_hook = config_hook


def config_from_payload(payload: Mapping[str, Any] | None) -> RunConfig:
    payload = payload or {}
    kwargs: dict[str, Any] = {}
    for key in _BOOL_OPTIONS:
        if key in payload:
            kwargs[key] = bool(payload[key])
    for key in _INT_OPTIONS:
        if payload.get(key) is not None:
            try:
                kwargs[key] = int(payload[key])
            except (TypeError, ValueError) as exc:
                raise CommandError(f"payload.{key} must be an integer") from exc
    try:
        config = RunConfig(**kwargs)
    except ValueError as exc:
        raise CommandError(str(exc)) from exc
    return _config_hook(config) if _config_hook is not None else config


async def run_from_command(ctx: CommandContext) -> dict[str, Any]:
    """campaign.start / campaign.resume runner (after the status change committed)."""
    cid = ctx.command.campaign_id
    if cid is None:
        raise CommandError(f"{ctx.command.kind} needs campaign_id")
    config = config_from_payload(ctx.command.payload)
    async with _runtime_factory() as rt:
        report = await run_campaign(cid, db=rt.pool, gateway=rt.gateway, config=config)
    snap = report.snapshot
    return {
        "stop_reason": report.stop_reason,
        "status": report.status_after,
        "rounds": report.rounds,
        "released": report.released,
        "cost_usd": report.cost_usd,
        "leads_counted": snap.get("leads_counted"),
        "lead_target": snap.get("lead_target"),
        "spend_usd": snap.get("spend_usd"),
        "error": report.error,
    }


async def compile_command(ctx: CommandContext) -> dict[str, Any]:
    """campaign.compile: a new campaign_spec version (templates; LLM extra terms on request)."""
    cid = ctx.command.campaign_id
    if cid is None:
        raise CommandError("campaign.compile needs campaign_id")
    payload = ctx.command.payload or {}
    max_places = payload.get("max_places")
    kwargs: dict[str, Any] = {
        "areas": payload.get("areas"),
        "max_places": int(max_places) if max_places is not None else None,
    }
    try:
        if payload.get("llm_extra_terms"):
            async with _runtime_factory() as rt:
                spec = await compile_campaign_spec(
                    cid, ctx.conn, gateway=rt.gateway, llm_extra_terms=True, **kwargs
                )
        else:
            spec = await compile_campaign_spec(cid, ctx.conn, **kwargs)
    except (LookupError, ValueError) as exc:
        raise CommandError(str(exc)) from exc
    feas = spec.get("feasibility") or {}
    return {
        "spec_version": spec.get("version"),
        "areas": [a.get("en") for a in spec.get("areas") or []],
        "maps_terms": {k: v.get("maps_terms", [])[:6] for k, v in (spec.get("icp_mapping") or {}).items()},
        "est_cost_usd": feas.get("est_cost_usd"),
        "warnings": feas.get("warnings", []),
    }


def register() -> None:
    """(Re-)register the runner and the compile handler (idempotent)."""
    register_campaign_runner(run_from_command, background=True)
    register_handler("campaign.compile", compile_command)


register()
