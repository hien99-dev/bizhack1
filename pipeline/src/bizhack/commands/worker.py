"""Outbox consumer: LISTEN bizhack_command with a polling fallback, one command at a time.

Per command: claim (own transaction) -> handler (own transaction, committed together with
status 'done') -> after-commit hooks (the campaign runner). Failures roll the handler back and
record the error: ``CommandError`` fails at once, anything else retries up to ``max_attempts``.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from psycopg import AsyncConnection

from bizhack.commands import handlers as h
from bizhack.commands.outbox import (
    DEFAULT_MAX_ATTEMPTS,
    NOTIFY_CHANNEL,
    AConn,
    Command,
    claim_next,
    complete,
    fail,
    requeue_stale,
)

log = logging.getLogger("bizhack.commands")

# Modules imported by the worker so they can register handlers / the campaign runner, when present.
DEFAULT_PLUGIN_MODULES = ("bizhack.campaign.commands",)
PLUGINS_ENV = "BIZHACK_COMMAND_PLUGINS"


@dataclass(slots=True)
class WorkerStats:
    done: int = 0
    failed: int = 0
    retried: int = 0
    reaped: int = 0
    commands: list[tuple[str, str, str]] = field(default_factory=list)  # (id, kind, final status)

    @property
    def processed(self) -> int:
        return self.done + self.failed + self.retried


def load_plugins(extra: Iterable[str] = ()) -> list[str]:
    """Import handler plugins: DEFAULT_PLUGIN_MODULES (skipped when the package does not exist yet),
    ``$BIZHACK_COMMAND_PLUGINS`` (comma-separated) and ``extra`` (both must import)."""
    loaded: list[str] = []
    for name in DEFAULT_PLUGIN_MODULES:
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name is None or not (
                name == exc.name or name.startswith(exc.name + ".")
            ):  # error inside it
                raise
            continue
        loaded.append(name)
    env = [m.strip() for m in os.environ.get(PLUGINS_ENV, "").split(",") if m.strip()]
    for name in [*env, *extra]:
        importlib.import_module(name)
        loaded.append(name)
    return loaded


class CommandWorker:
    def __init__(
        self,
        conninfo: str,
        *,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        poll_interval_s: float = 5.0,
        stale_after_s: float = 900.0,
        kinds: tuple[str, ...] | None = None,
        retry_backoff_s: float = 10.0,
    ) -> None:
        self.conninfo = conninfo
        self.retry_backoff_s = retry_backoff_s
        self.max_attempts = max_attempts
        self.poll_interval_s = poll_interval_s
        self.stale_after_s = stale_after_s
        self.kinds = kinds
        self.stats = WorkerStats()
        self._stop = asyncio.Event()
        self._background: set[asyncio.Task[None]] = set()

    def stop(self) -> None:
        self._stop.set()

    async def _connect(self) -> AConn:
        return await AsyncConnection.connect(
            self.conninfo, autocommit=True, application_name="bizhack-commands"
        )

    # ------------------------------------------------------------------ one command

    async def process_one(self, conn: AConn) -> Command | None:
        """Claim and run the next pending command; None when the queue is empty."""
        cmd = await claim_next(conn, kinds=self.kinds, retry_backoff_s=self.retry_backoff_s)
        if cmd is None:
            return None
        ctx = h.CommandContext(command=cmd, conn=conn)
        try:
            fn = h.get_handler(cmd.kind)
            async with conn.transaction():
                result = await h.call_handler(fn, ctx)
                if not ctx.after_commit:
                    await complete(conn, cmd.id, _jsonable(result))
            if ctx.after_commit:
                runner = h.campaign_runner()
                if runner is not None and runner.background:
                    await complete(conn, cmd.id, _jsonable(result))
                    self._spawn_background(cmd, ctx)
                else:
                    result["runner_result"] = await self._run_after_commit(ctx)
                    await complete(conn, cmd.id, _jsonable(result))
        except h.CommandError as exc:
            await fail(conn, cmd.id, str(exc))
            self._record(cmd, "failed")
            log.warning("command %s %s failed: %s", cmd.kind, cmd.id, exc)
            return cmd
        except Exception as exc:  # noqa: BLE001 - recorded on the row, worker keeps going
            retry = cmd.attempts < self.max_attempts
            status = await fail(conn, cmd.id, f"{type(exc).__name__}: {exc}", retry=retry)
            self._record(cmd, "retry" if status == "pending" else "failed")
            log.exception(
                "command %s %s raised (attempt %s/%s)", cmd.kind, cmd.id, cmd.attempts, self.max_attempts
            )
            return cmd
        self._record(cmd, "done")
        log.info("command %s %s done", cmd.kind, cmd.id)
        return cmd

    async def _run_after_commit(self, ctx: h.CommandContext) -> Any:
        results = [await fn() for fn in ctx.after_commit]
        return results[0] if len(results) == 1 else results

    def _spawn_background(self, cmd: Command, ctx: h.CommandContext) -> None:
        async def _bg() -> None:
            outcome: dict[str, Any]
            try:
                outcome = {"ok": True, "result": await self._run_after_commit(ctx)}
            except Exception as exc:  # noqa: BLE001
                log.exception("background runner for command %s failed", cmd.id)
                outcome = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            try:
                async with await self._connect() as conn:
                    await conn.execute(
                        "update command set result = coalesce(result, '{}'::jsonb) || jsonb_build_object("
                        "'runner_outcome', %s::jsonb) where id = %s",
                        (json.dumps(outcome, default=str), cmd.id),
                    )
            except Exception:  # noqa: BLE001
                log.exception("could not record the runner outcome of command %s", cmd.id)

        # The hook's connection is the worker's; give background runners their own.
        task = asyncio.create_task(self._with_own_conn(ctx, _bg))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _with_own_conn(self, ctx: h.CommandContext, body: Any) -> None:
        async with await self._connect() as conn:
            ctx.conn = conn
            await body()

    def _record(self, cmd: Command, outcome: str) -> None:
        if outcome == "done":
            self.stats.done += 1
        elif outcome == "retry":
            self.stats.retried += 1
        else:
            self.stats.failed += 1
        self.stats.commands.append((str(cmd.id), cmd.kind, outcome))

    # ------------------------------------------------------------------ loops

    async def drain(self, conn: AConn) -> int:
        """Process claimable commands until none is left (or stop()); returns how many ran.

        Retried commands wait ``retry_backoff_s`` x attempts before they are claimable again.
        """
        n = 0
        while not self._stop.is_set():
            cmd = await self.process_one(conn)
            if cmd is None:
                break
            n += 1
        return n

    async def run_once(self) -> WorkerStats:
        """Reap stale rows, drain the queue, wait for background runners, return the stats."""
        async with await self._connect() as conn:
            self.stats.reaped += await requeue_stale(
                conn, older_than_s=self.stale_after_s, max_attempts=self.max_attempts
            )
            await self.drain(conn)
        await self.wait_background()
        return self.stats

    async def wait_background(self) -> None:
        if self._background:
            await asyncio.gather(*list(self._background), return_exceptions=True)

    async def run_forever(self) -> WorkerStats:
        """LISTEN for new commands; poll every ``poll_interval_s`` as a fallback (missed NOTIFYs,
        retries, poolers that drop LISTEN). Needs a session-mode connection for LISTEN."""
        async with await self._connect() as listen_conn, await self._connect() as conn:
            await listen_conn.execute(f"listen {NOTIFY_CHANNEL}")
            log.info("listening on %s (poll every %.1fs)", NOTIFY_CHANNEL, self.poll_interval_s)
            last_reap = 0.0
            loop = asyncio.get_running_loop()
            while not self._stop.is_set():
                if loop.time() - last_reap > 60:
                    self.stats.reaped += await requeue_stale(
                        conn, older_than_s=self.stale_after_s, max_attempts=self.max_attempts
                    )
                    last_reap = loop.time()
                await self.drain(conn)
                await self._wait_for_work(listen_conn)
            await self.wait_background()
        return self.stats

    async def _wait_for_work(self, listen_conn: AConn) -> None:
        """Return on a NOTIFY, after ``poll_interval_s``, or within ~1 s of stop()."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.poll_interval_s
        while not self._stop.is_set():
            remaining = deadline - loop.time()
            if remaining <= 0:
                return
            async for _ in listen_conn.notifies(timeout=min(remaining, 1.0), stop_after=1):
                return


def _jsonable(value: dict[str, Any]) -> dict[str, Any]:
    """Round-trip through JSON so handler results with UUIDs, dates or decimals store cleanly."""
    return json.loads(json.dumps(value, default=str))
