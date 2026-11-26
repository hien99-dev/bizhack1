"""Outbox primitives on table ``command``: enqueue, claim (SKIP LOCKED), complete, fail, requeue."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

COMMAND_KINDS = (
    "campaign.compile",
    "campaign.start",
    "campaign.pause",
    "campaign.resume",
    "campaign.release",
    "campaign.cancel",
    "org.rerun_stage",
)
NOTIFY_CHANNEL = "bizhack_command"
DEFAULT_MAX_ATTEMPTS = 3
_COLUMNS = (
    "id, kind, campaign_id, org_id, payload, status, attempts, error, result, created_by, created_at, "
    "started_at, finished_at"
)

type AConn = AsyncConnection[Any]


@dataclass(frozen=True, slots=True)
class Command:
    id: UUID
    kind: str
    campaign_id: UUID | None
    org_id: UUID | None
    payload: dict[str, Any]
    status: str
    attempts: int
    error: str | None
    result: dict[str, Any] | None
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Command:
        return cls(**{f.name: row[f.name] for f in fields(cls)})


async def enqueue(
    conn: AConn,
    kind: str,
    *,
    campaign_id: UUID | str | None = None,
    org_id: UUID | str | None = None,
    payload: Mapping[str, Any] | None = None,
    created_by: str | None = None,
) -> UUID:
    """Insert a pending command (what the console does); NOTIFY fires on commit."""
    if kind not in COMMAND_KINDS:
        raise ValueError(f"unknown command kind {kind!r}")
    cur = await conn.execute(
        """
        insert into command (kind, campaign_id, org_id, payload, created_by)
        values (%s, %s, %s, %s, %s) returning id
        """,
        (kind, campaign_id, org_id, Jsonb(dict(payload or {})), created_by),
    )
    row = await cur.fetchone()
    assert row is not None
    return row[0]


async def claim_next(
    conn: AConn, *, kinds: tuple[str, ...] | None = None, retry_backoff_s: float = 0.0
) -> Command | None:
    """Atomically move the oldest claimable pending command to ``running`` (attempts + 1).

    Uses ``FOR UPDATE SKIP LOCKED`` so concurrent workers never claim the same row. A command that
    was already tried becomes claimable ``retry_backoff_s`` x attempts after its last start.
    Commits when ``conn`` is in autocommit mode; otherwise runs inside the caller's transaction.
    """
    where = (
        "status = 'pending' and (attempts = 0 or started_at is null"
        " or started_at <= now() - make_interval(secs => %(backoff)s * attempts))"
    ) + (" and kind = any(%(kinds)s)" if kinds else "")
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            f"""
            update command c
            set status = 'running', attempts = c.attempts + 1, started_at = now(), finished_at = null
            where c.id = (
              select id from command where {where}
              order by created_at, id
              for update skip locked
              limit 1
            )
            returning {_COLUMNS}
            """,
            {"kinds": list(kinds or ()), "backoff": float(retry_backoff_s)},
        )
        row = await cur.fetchone()
    return Command.from_row(row) if row else None


async def complete(conn: AConn, command_id: UUID, result: Mapping[str, Any] | None = None) -> None:
    await conn.execute(
        """
        update command set status = 'done', result = %s, error = null, finished_at = now()
        where id = %s
        """,
        (Jsonb(dict(result or {})), command_id),
    )


async def fail(
    conn: AConn,
    command_id: UUID,
    error: str,
    *,
    retry: bool = False,
    result: Mapping[str, Any] | None = None,
) -> str:
    """Record an error. ``retry`` puts the command back to ``pending``; otherwise ``failed``.

    Returns the new status.
    """
    status = "pending" if retry else "failed"
    await conn.execute(
        """
        update command
        set status = %s, error = %s, result = coalesce(%s, result),
            finished_at = case when %s = 'failed' then now() end
        where id = %s
        """,
        (status, error[:4000], Jsonb(dict(result)) if result is not None else None, status, command_id),
    )
    return status


async def requeue_stale(
    conn: AConn, *, older_than_s: float = 900, max_attempts: int = DEFAULT_MAX_ATTEMPTS
) -> int:
    """Reaper: ``running`` commands older than ``older_than_s`` (a worker died) go back to pending,
    or to failed once they used ``max_attempts``. Returns how many rows changed."""
    cur = await conn.execute(
        """
        update command
        set status = case when attempts >= %(max)s then 'failed' else 'pending' end,
            error = coalesce(error || E'\\n', '') || 'worker lost while running (reaped)',
            finished_at = case when attempts >= %(max)s then now() end
        where status = 'running' and started_at < now() - make_interval(secs => %(age)s)
        """,
        {"max": max_attempts, "age": older_than_s},
    )
    return cur.rowcount


async def get_command(conn: AConn, command_id: UUID | str) -> Command | None:
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(f"select {_COLUMNS} from command where id = %s", (command_id,))
        row = await cur.fetchone()
    return Command.from_row(row) if row else None
