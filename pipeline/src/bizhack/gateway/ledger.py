"""Cost ledger: one ``provider_call`` row per adapter attempt (incl. cache hits and blocks)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from bizhack.gateway.pgconn import AsyncDB, connection

CallStatus = Literal["ok", "error", "fallback", "budget_blocked"]

# Exact column order of public.provider_call (shared interface).
PROVIDER_CALL_COLUMNS: tuple[str, ...] = (
    "id",
    "ts",
    "provider",
    "adapter",
    "adapter_version",
    "capability",
    "purpose",
    "campaign_id",
    "org_id",
    "stage",
    "units",
    "unit_type",
    "est_usd",
    "actual_usd",
    "request_hash",
    "cache_hit",
    "status",
    "error_class",
    "latency_ms",
    "external_run_id",
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ProviderCallRecord(BaseModel):
    """A ledger row. ``adapter`` holds the route key (adapter plus model/actor qualifier)."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    ts: datetime = Field(default_factory=_utcnow)
    provider: str
    adapter: str
    adapter_version: str
    capability: str
    purpose: str
    campaign_id: UUID | None = None
    org_id: UUID | None = None
    stage: str | None = None
    units: float = 0.0
    unit_type: str = "none"
    est_usd: float = 0.0
    actual_usd: float | None = None
    request_hash: str
    cache_hit: bool = False
    status: CallStatus
    error_class: str | None = None
    latency_ms: int = 0
    external_run_id: str | None = None

    @property
    def spend_usd(self) -> float:
        """Spend as the ledger counts it: actual when known, else the estimate."""
        return self.actual_usd if self.actual_usd is not None else self.est_usd


class Ledger(Protocol):
    async def record(self, rec: ProviderCallRecord) -> None: ...

    async def spend(
        self,
        campaign_id: UUID | None = None,
        provider: str | None = None,
        since: datetime | None = None,
    ) -> float: ...


class InMemoryLedger:
    """Ledger for tests and dry runs."""

    def __init__(self) -> None:
        self.records: list[ProviderCallRecord] = []

    async def record(self, rec: ProviderCallRecord) -> None:
        self.records.append(rec)

    async def spend(
        self,
        campaign_id: UUID | None = None,
        provider: str | None = None,
        since: datetime | None = None,
    ) -> float:
        return sum(
            r.spend_usd
            for r in self.records
            if (campaign_id is None or r.campaign_id == campaign_id)
            and (provider is None or r.provider == provider)
            and (since is None or r.ts >= since)
        )


class PostgresLedger:
    """Ledger backed by ``public.provider_call`` (psycopg 3 async)."""

    def __init__(self, db: AsyncDB, *, schema: str = "public", table: str = "provider_call") -> None:
        self._db = db
        self._table = sql.Identifier(schema, table)
        self._insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            self._table,
            sql.SQL(", ").join(sql.Identifier(c) for c in PROVIDER_CALL_COLUMNS),
            sql.SQL(", ").join(sql.Placeholder() * len(PROVIDER_CALL_COLUMNS)),
        )

    async def record(self, rec: ProviderCallRecord) -> None:
        values = rec.model_dump()
        async with connection(self._db) as conn:
            await conn.execute(self._insert, [values[c] for c in PROVIDER_CALL_COLUMNS])

    async def spend(
        self,
        campaign_id: UUID | None = None,
        provider: str | None = None,
        since: datetime | None = None,
    ) -> float:
        query, args = self.spend_query(campaign_id=campaign_id, provider=provider, since=since)
        async with connection(self._db) as conn:
            cur = await conn.execute(query, args)
            row = await cur.fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0

    def spend_query(
        self,
        *,
        campaign_id: UUID | None = None,
        provider: str | None = None,
        since: datetime | None = None,
    ) -> tuple[sql.Composed, list[object]]:
        """Build ``SELECT SUM(coalesce(actual_usd, est_usd))`` with optional filters."""
        clauses: list[sql.Composable] = []
        args: list[object] = []
        for column, op, value in (
            ("campaign_id", "=", campaign_id),
            ("provider", "=", provider),
            ("ts", ">=", since),
        ):
            if value is not None:
                clauses.append(sql.SQL("{} {} %s").format(sql.Identifier(column), sql.SQL(op)))
                args.append(value)
        query = sql.SQL("SELECT coalesce(sum(coalesce(actual_usd, est_usd)), 0)::float8 FROM {}").format(
            self._table
        )
        if clauses:
            query = query + sql.SQL(" WHERE ") + sql.SQL(" AND ").join(clauses)
        return query, args
