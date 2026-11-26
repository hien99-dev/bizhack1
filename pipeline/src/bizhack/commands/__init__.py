"""Web -> pipeline command outbox (table ``command``, NOTIFY channel ``bizhack_command``).

Producers (the console) insert pending rows; ``bizhack worker commands`` consumes them. Other
packages extend it with ``register_handler(kind, fn)`` and ``register_campaign_runner(fn)``; the
worker imports ``bizhack.campaign.commands`` (when it exists) and ``$BIZHACK_COMMAND_PLUGINS``
so those registrations happen before it starts.
"""

from __future__ import annotations

from bizhack.commands.handlers import (
    CommandContext,
    CommandError,
    campaign_runner,
    get_handler,
    handler,
    register_campaign_runner,
    register_handler,
)
from bizhack.commands.outbox import (
    COMMAND_KINDS,
    NOTIFY_CHANNEL,
    Command,
    claim_next,
    complete,
    enqueue,
    fail,
    get_command,
    requeue_stale,
)
from bizhack.commands.worker import CommandWorker, WorkerStats, load_plugins

__all__ = [
    "COMMAND_KINDS",
    "NOTIFY_CHANNEL",
    "Command",
    "CommandContext",
    "CommandError",
    "CommandWorker",
    "WorkerStats",
    "campaign_runner",
    "claim_next",
    "complete",
    "enqueue",
    "fail",
    "get_command",
    "get_handler",
    "handler",
    "load_plugins",
    "register_campaign_runner",
    "register_handler",
    "requeue_stale",
]
