"""``bizhack worker commands``: run the command outbox consumer."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import signal
from typing import Annotated

import typer

from bizhack.db.conn import database_url


def register_worker(worker_app: typer.Typer) -> None:
    worker_app.command("commands")(commands)


def commands(
    once: Annotated[bool, typer.Option("--once", help="Process pending commands, then exit.")] = False,
    poll_interval: Annotated[float, typer.Option(help="Seconds between polls (LISTEN fallback).")] = 5.0,
    max_attempts: Annotated[int, typer.Option(min=1, help="Attempts before a command is failed.")] = 3,
    plugin: Annotated[
        list[str] | None, typer.Option("--plugin", help="Extra module(s) that register handlers.")
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Consume the web -> pipeline command outbox (LISTEN bizhack_command + polling)."""
    from bizhack.commands.handlers import campaign_runner
    from bizhack.commands.worker import CommandWorker, load_plugins

    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    loaded = load_plugins(plugin or ())
    typer.echo(
        f"plugins: {', '.join(loaded) or '(none)'}; campaign runner: "
        f"{'registered' if campaign_runner() else 'none (campaign.start only sets status)'}"
    )
    worker = CommandWorker(database_url(), max_attempts=max_attempts, poll_interval_s=poll_interval)

    async def _main() -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError, RuntimeError):  # non-Unix event loops
                loop.add_signal_handler(sig, worker.stop)
        if once:
            await worker.run_once()
        else:
            await worker.run_forever()

    asyncio.run(_main())
    s = worker.stats
    typer.echo(f"commands: {s.done} done, {s.failed} failed, {s.retried} to retry, {s.reaped} reaped")
