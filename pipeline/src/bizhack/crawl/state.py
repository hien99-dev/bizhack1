"""campaign_org state machine and campaign loading shared by the S5-S11 stage entry points.

released -> fetching -> fetched -> prefiltered -> qualifying -> qualified | rejected | uncertain |
parked | social_pending -> (qualified) -> people_pending -> email_pending -> lead_ready | no_contact;
any stage may set failed. Claims are compare-and-set (FOR UPDATE SKIP LOCKED), so two workers never
take the same org; rows stuck in an in-progress status longer than `stale_after_s` are re-claimable
(the reaper rule). Writes use their own short transactions: never hold one across network calls.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict, Field

from bizhack.gateway.budget import BudgetPolicy
from bizhack.gateway.pgconn import AsyncDB, connection

STATUSES = (
    "candidate", "released", "fetching", "fetched", "prefiltered", "qualifying", "qualified", "rejected",
    "uncertain", "parked", "social_pending", "people_pending", "email_pending", "lead_ready", "no_contact",
    "failed",
)  # fmt: skip
DEFAULT_STALE_AFTER_S = 900
MAX_ATTEMPTS = 4


class Campaign(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str
    country: str
    icp_keys: list[str]
    condition_text: str
    condition_key: str | None = None
    personas: list[str] = Field(default_factory=list)
    recency_months: int = 12
    budget_usd: float = 0.0
    min_contact_tier: str | None = None
    max_people_per_org: int = 2
    lead_target: int = 1
    lead_unit: str = "org"
    status: str = "draft"
    levers: dict[str, Any] = Field(default_factory=dict)
    spec_lexicon: dict[str, Any] = Field(default_factory=dict)
    spec_persona_map: dict[str, Any] = Field(default_factory=dict)

    def budget(self) -> BudgetPolicy:
        """Per-campaign spend cap for gateway.run (budget_usd = 0 means nothing may be spent)."""
        return BudgetPolicy(campaign_cap_usd=float(self.budget_usd))


class StageReport(BaseModel):
    """What one process_<stage> call did. `statuses` counts the status each claimed org ended in."""

    stage: str
    campaign_id: UUID
    claimed: int = 0
    statuses: dict[str, int] = Field(default_factory=dict)
    errors: dict[str, int] = Field(default_factory=dict)
    cost_usd: float = 0.0
    budget_blocked: bool = False
    details: dict[str, Any] = Field(default_factory=dict)

    def count(self, status: str, error: str | None = None) -> None:
        self.statuses[status] = self.statuses.get(status, 0) + 1
        if error:
            self.errors[error] = self.errors.get(error, 0) + 1

    def merge_errors(self, errors: Counter[str]) -> None:
        for k, v in errors.items():
            self.errors[k] = self.errors.get(k, 0) + v


class Tx:
    """Short transactions on a pool, or on one connection (serialised with a lock)."""

    def __init__(self, db: AsyncDB) -> None:
        self.db = db
        self.is_pool = isinstance(db, AsyncConnectionPool)
        self._lock = None if self.is_pool else asyncio.Lock()

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[AsyncConnection[Any]]:
        if self._lock is None:
            async with connection(self.db) as conn:
                yield conn
        else:
            async with self._lock, connection(self.db) as conn:
                yield conn

    def concurrency(self, wanted: int) -> int:
        """A bare connection is shared with the gateway ledger: run orgs one at a time."""
        return max(1, wanted) if self.is_pool else 1


def _num(value: Any) -> Any:
    return float(value) if isinstance(value, Decimal) else value


async def fetch_all(conn: AsyncConnection[Any], query: str, params: Any = None) -> list[dict[str, Any]]:
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, params)
        return [{k: _num(v) for k, v in row.items()} for row in await cur.fetchall()]


async def fetch_one(conn: AsyncConnection[Any], query: str, params: Any = None) -> dict[str, Any] | None:
    rows = await fetch_all(conn, query, params)
    return rows[0] if rows else None


async def load_campaign(conn: AsyncConnection[Any], campaign_id: UUID) -> Campaign:
    row = await fetch_one(
        conn,
        """
        select c.id, c.name, c.country, c.icp_keys, c.condition_text, c.condition_key, c.personas,
               c.recency_months, c.budget_usd, c.min_contact_tier, c.max_people_per_org, c.lead_target,
               c.lead_unit, c.status, c.levers,
               coalesce(s.lexicon, '{}'::jsonb) as spec_lexicon,
               coalesce(s.persona_map, '{}'::jsonb) as spec_persona_map
        from campaign c
        left join lateral (
          select cs.lexicon, cs.persona_map from campaign_spec cs
          where cs.campaign_id = c.id
          order by (cs.version = c.current_spec_version) desc, cs.version desc
          limit 1
        ) s on true
        where c.id = %s
        """,
        (campaign_id,),
    )
    if row is None:
        raise LookupError(f"campaign {campaign_id} not found")
    personas = row.get("personas") or []
    row["personas"] = [p for p in personas if isinstance(p, str)]
    return Campaign.model_validate(row)


async def claim(
    conn: AsyncConnection[Any],
    campaign_id: UUID,
    org_ids: Sequence[UUID] | None,
    from_statuses: Sequence[str],
    to_status: str,
    *,
    limit: int = 200,
    stale_after_s: int = DEFAULT_STALE_AFTER_S,
    max_attempts: int = MAX_ATTEMPTS,
) -> list[UUID]:
    """Move eligible rows to `to_status` and return their org ids (highest priority first).

    Rows already in `to_status` are taken too when nobody holds them: attempts = 0 (queued there by
    the console's org.rerun_stage) or updated_at older than `stale_after_s` (a crashed worker).
    Rows that used up `max_attempts` are left alone.
    """
    rows = await fetch_all(
        conn,
        """
        with picked as (
          select id from campaign_org
          where campaign_id = %(c)s
            and (%(ids)s::uuid[] is null or org_id = any(%(ids)s::uuid[]))
            and attempts < %(max_attempts)s
            and (status = any(%(from)s::text[])
                 or (status = %(to)s
                     and (attempts = 0 or updated_at < now() - make_interval(secs => %(stale)s))))
          order by priority desc, updated_at
          limit %(limit)s
          for update skip locked
        )
        update campaign_org co set status = %(to)s, attempts = co.attempts + 1
        from picked where co.id = picked.id
        returning co.org_id
        """,
        {
            "c": campaign_id,
            "ids": list(org_ids) if org_ids is not None else None,
            "from": list(from_statuses),
            "to": to_status,
            "stale": stale_after_s,
            "limit": limit,
            "max_attempts": max_attempts,
        },
    )
    return [r["org_id"] for r in rows]


async def set_status(
    conn: AsyncConnection[Any],
    campaign_id: UUID,
    org_id: UUID,
    status: str,
    *,
    expect: str | Sequence[str] | None = None,
    error: str | None = None,
    add_cost_usd: float = 0.0,
    prefilter_band: str | None = None,
    verdict_id: UUID | None = None,
    reset_attempts: bool = True,
) -> bool:
    """Compare-and-set (when `expect` is given) the org's status; returns False if it moved on.

    `attempts` counts tries of the current stage: moving on resets it; pass reset_attempts=False
    when putting an org back in its queue after a failed try."""
    if status not in STATUSES:
        raise ValueError(f"unknown campaign_org status {status!r}")
    expected = [expect] if isinstance(expect, str) else (list(expect) if expect is not None else None)
    cur = await conn.execute(
        """
        update campaign_org set
          status = %(status)s,
          last_error_class = %(error)s,
          cost_usd = cost_usd + %(cost)s,
          prefilter_band = coalesce(%(band)s, prefilter_band),
          verdict_id = coalesce(%(verdict)s, verdict_id),
          attempts = case when %(reset)s then 0 else attempts end
        where campaign_id = %(c)s and org_id = %(o)s
          and (%(expect)s::text[] is null or status = any(%(expect)s::text[]))
        """,
        {
            "status": status,
            "error": error,
            "cost": add_cost_usd,
            "band": prefilter_band,
            "verdict": verdict_id,
            "c": campaign_id,
            "o": org_id,
            "expect": expected,
            "reset": reset_attempts,
        },  # fmt: skip
    )
    return cur.rowcount > 0
