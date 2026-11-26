"""Ledger, cache and budget units (Postgres classes exercised against a fake async connection)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from bizhack.gateway import (
    PROVIDER_CALL_COLUMNS,
    BudgetExceeded,
    BudgetPolicy,
    CallContext,
    InMemoryCache,
    InMemoryLedger,
    PostgresCache,
    PostgresLedger,
    ProviderCallRecord,
)
from bizhack.gateway.hashing import cache_key, canonical_json, request_hash


def record(**overrides) -> ProviderCallRecord:
    fields = {
        "provider": "openrouter",
        "adapter": "openrouter:m",
        "adapter_version": "1",
        "capability": "llm",
        "purpose": "qualify",
        "request_hash": "h",
        "status": "ok",
    }
    return ProviderCallRecord(**(fields | overrides))


class FakeCursor:
    def __init__(self, row):
        self.row = row

    async def fetchone(self):
        return self.row


class FakeConn:
    """Mimics the psycopg AsyncConnection surface used by the ledger/cache."""

    def __init__(self, row=None):
        self.row = row
        self.executed: list[tuple[object, object]] = []
        self.transactions = 0

    @asynccontextmanager
    async def transaction(self):
        self.transactions += 1
        yield

    async def execute(self, query, params=None):
        self.executed.append((query, params))
        return FakeCursor(self.row)


async def test_in_memory_ledger_spend_filters():
    ledger = InMemoryLedger()
    c1, c2 = uuid4(), uuid4()
    old = datetime.now(UTC) - timedelta(days=2)
    await ledger.record(record(campaign_id=c1, actual_usd=0.5))
    await ledger.record(record(campaign_id=c1, est_usd=0.25))  # no actual -> estimate counts
    await ledger.record(record(campaign_id=c2, provider="apify", actual_usd=1.0, ts=old))
    await ledger.record(record(campaign_id=c2, status="budget_blocked", est_usd=9.0, actual_usd=0.0))
    assert await ledger.spend() == pytest.approx(1.75)
    assert await ledger.spend(campaign_id=c1) == pytest.approx(0.75)
    assert await ledger.spend(provider="apify") == pytest.approx(1.0)
    assert await ledger.spend(since=datetime.now(UTC) - timedelta(hours=1)) == pytest.approx(0.75)


async def test_postgres_ledger_insert_uses_exact_columns():
    conn = FakeConn()
    ledger = PostgresLedger(conn)  # type: ignore[arg-type]
    rec = record(campaign_id=uuid4(), units=1100, unit_type="tokens", est_usd=0.001, actual_usd=0.0009)
    await ledger.record(rec)
    query, params = conn.executed[0]
    text = query.as_string(None)
    assert text.startswith('INSERT INTO "public"."provider_call" (')
    for column in PROVIDER_CALL_COLUMNS:
        assert f'"{column}"' in text
    assert params == [getattr(rec, c) for c in PROVIDER_CALL_COLUMNS]
    assert conn.transactions == 1
    assert len(PROVIDER_CALL_COLUMNS) == 20


async def test_postgres_ledger_spend_query():
    conn = FakeConn(row=(0.42,))
    ledger = PostgresLedger(conn)  # type: ignore[arg-type]
    campaign, since = uuid4(), datetime(2026, 11, 25, tzinfo=UTC)
    assert await ledger.spend(campaign_id=campaign, provider="apify", since=since) == pytest.approx(0.42)
    query, params = conn.executed[0]
    text = query.as_string(None)
    assert "sum(coalesce(actual_usd, est_usd))" in text
    assert '"campaign_id" = %s AND "provider" = %s AND "ts" >= %s' in text
    assert params == [campaign, "apify", since]
    unfiltered, args = ledger.spend_query()
    assert "WHERE" not in unfiltered.as_string(None) and args == []


async def test_in_memory_cache_ttl_and_copy():
    now = [0.0]
    cache = InMemoryCache(clock=lambda: now[0])
    value = {"a": [1]}
    await cache.set("k", value, ttl_s=10)
    value["a"].append(2)
    assert await cache.get("k") == {"a": [1]}
    await cache.set("none", None, ttl_s=10)
    assert await cache.get("none") is None and len(cache) == 1
    now[0] = 10.0
    assert await cache.get("k") is None and len(cache) == 0


async def test_postgres_cache_queries():
    conn = FakeConn(row=({"v": 1},))
    cache = PostgresCache(conn, "serp_cache")  # type: ignore[arg-type]
    assert await cache.get("abc") == {"v": 1}
    await cache.set("abc", {"v": 2}, ttl_s=60)
    (get_q, get_p), (set_q, set_p) = conn.executed
    assert '"public"."serp_cache"' in get_q.as_string(None) and get_p == ["abc"]
    assert "ON CONFLICT (key) DO UPDATE" in set_q.as_string(None)
    assert set_p[0] == "abc" and set_p[1].obj == {"v": 2} and set_p[2] == 60.0
    with pytest.raises(ValueError):
        PostgresCache(conn, "users")  # type: ignore[arg-type]


async def test_budget_policy_daily_window():
    ledger = InMemoryLedger()
    now = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
    await ledger.record(record(provider="apify", actual_usd=0.8, ts=now - timedelta(hours=13)))  # yesterday
    await ledger.record(record(provider="apify", actual_usd=0.5, ts=now - timedelta(hours=1)))
    policy = BudgetPolicy(provider_daily_caps={"apify": 1.0}, now=lambda: now)
    await policy.check(ledger, CallContext(), "apify", 0.5)  # 0.5 + 0.5 == cap: allowed
    with pytest.raises(BudgetExceeded) as info:
        await policy.check(ledger, CallContext(), "apify", 0.6)
    assert (info.value.scope, info.value.spent_usd) == ("provider_daily", pytest.approx(0.5))
    await policy.check(ledger, CallContext(), "serper", 100.0)  # uncapped provider
    await BudgetPolicy(campaign_cap_usd=0.0).check(ledger, CallContext(), "apify", 1.0)  # no campaign in ctx


def test_hashing_is_deterministic_and_param_sensitive():
    from pydantic import BaseModel

    class Schema(BaseModel):
        x: int

    req_a = {"b": 1, "a": [Schema(x=1)], "schema": Schema}
    req_b = {"schema": Schema, "a": [Schema(x=1)], "b": 1}
    assert canonical_json(req_a) == canonical_json(req_b)
    assert request_hash(req_a) == request_hash(req_b)
    assert cache_key("openrouter", {"model": "a"}, req_a) != cache_key("openrouter", {"model": "b"}, req_a)
    assert canonical_json({"name": "Dječji vrtić"}) == '{"name":"Dječji vrtić"}'
