"""Router behaviour with scripted adapters: circuit breaker, fallthrough, budget, routing filters."""

from __future__ import annotations

from uuid import uuid4

import pytest

from bizhack.gateway import (
    BudgetExceeded,
    BudgetPolicy,
    CallContext,
    Capability,
    CircuitBreaker,
    Gateway,
    InMemoryCache,
    InMemoryLedger,
    NoRouteAvailable,
    PermanentError,
    RouteTable,
    TransientError,
)
from bizhack.gateway.testing import FakeAdapter


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class Sleeps(list):
    async def __call__(self, seconds: float) -> None:
        self.append(seconds)


def two_routes() -> RouteTable:
    return RouteTable.from_dict({"serp": {"default": [{"adapter": "primary"}, {"adapter": "secondary"}]}})


def gateway(routes: RouteTable, *adapters: FakeAdapter, **kwargs) -> tuple[Gateway, InMemoryLedger, Sleeps]:
    ledger, sleeps = InMemoryLedger(), Sleeps()
    gw = Gateway(routes, {a.name: a for a in adapters}, ledger, sleep=sleeps, **kwargs)
    return gw, ledger, sleeps


async def test_circuit_opens_after_errors_and_route_is_skipped():
    clock = Clock()
    primary = FakeAdapter("primary", default=PermanentError("down"))
    secondary = FakeAdapter("secondary", default="from-secondary")
    gw, ledger, _ = gateway(two_routes(), primary, secondary, breaker=CircuitBreaker(clock=clock))

    for i in range(10):
        result = await gw.run(Capability.SERP, "ig_lookup", {"q": i})
        assert result.fallback_used and result.value == "from-secondary"
    assert gw.breaker.state("primary") == "open"
    assert len(primary.calls) == 10

    result = await gw.run(Capability.SERP, "ig_lookup", {"q": "skip"})
    assert len(primary.calls) == 10  # skipped: circuit open
    assert result.adapter == "secondary" and result.fallback_used
    assert [r.status for r in ledger.records[-1:]] == ["fallback"]
    assert sum(r.status == "error" for r in ledger.records) == 10

    clock.t += 15 * 60  # cooldown over -> half-open trial
    primary.default = "from-primary"
    result = await gw.run(Capability.SERP, "ig_lookup", {"q": "trial"})
    assert result.adapter == "primary" and not result.fallback_used
    assert gw.breaker.state("primary") == "closed"


def test_circuit_breaker_thresholds():
    clock = Clock()
    breaker = CircuitBreaker(clock=clock)
    for _ in range(9):
        breaker.record("a", ok=False)
    assert breaker.state("a") == "closed"  # below min_calls
    breaker.record("a", ok=False)
    assert breaker.is_open("a")

    for _ in range(15):
        breaker.record("b", ok=True)
    for _ in range(5):
        breaker.record("b", ok=False)
    assert not breaker.is_open("b")  # 25% < 30%
    breaker.record("b", ok=False)  # window slides: 6/20 = 30%
    assert breaker.is_open("b")

    clock.t += 900
    assert not breaker.is_open("b") and breaker.state("b") == "half_open"
    breaker.record("b", ok=False)  # failed trial re-opens
    assert breaker.is_open("b")


async def test_transient_retries_exhaust_then_fall_through():
    primary = FakeAdapter("primary", default=TransientError("503"))
    secondary = FakeAdapter("secondary", default="ok")
    gw, ledger, sleeps = gateway(two_routes(), primary, secondary)
    result = await gw.run(Capability.SERP, "q", {"q": 1})
    assert len(primary.calls) == 4 and result.value == "ok"
    assert len(sleeps) == 3 and all(0 < s <= 20 for s in sleeps)
    assert [r.status for r in ledger.records] == ["error", "fallback"]


async def test_retry_after_is_capped():
    primary = FakeAdapter("primary", outcomes=[TransientError("429", retry_after=500)], default="ok")
    gw, _, sleeps = gateway(two_routes(), primary, FakeAdapter("secondary"), max_retry_after_s=60)
    await gw.run(Capability.SERP, "q", {"q": 1})
    assert sleeps == [60]


async def test_provider_daily_cap_falls_through_to_other_provider():
    primary = FakeAdapter("primary", provider="apify", est_usd=0.01, default="a")
    secondary = FakeAdapter("secondary", provider="serper", est_usd=0.001, default="s")
    policy = BudgetPolicy(provider_daily_caps={"apify": 0.005})
    gw, ledger, _ = gateway(two_routes(), primary, secondary, budget=policy)
    result = await gw.run(Capability.SERP, "q", {"q": 1})
    assert result.value == "s" and result.fallback_used and primary.calls == []
    assert [(r.status, r.provider) for r in ledger.records] == [
        ("budget_blocked", "apify"),
        ("fallback", "serper"),
    ]


async def test_per_call_budget_override_and_campaign_spend():
    campaign = uuid4()
    adapter = FakeAdapter("primary", est_usd=0.4, cost_usd=0.5, default="x")
    gw, ledger, _ = gateway(two_routes(), adapter)
    policy = BudgetPolicy(campaign_cap_usd=1.0)
    ctx = CallContext(campaign_id=campaign)
    await gw.run(Capability.SERP, "q", {"q": 1}, ctx, budget=policy)
    await gw.run(Capability.SERP, "q", {"q": 2}, ctx, budget=policy)  # 0.5 + 0.4 <= 1.0
    with pytest.raises(BudgetExceeded):
        await gw.run(Capability.SERP, "q", {"q": 3}, ctx, budget=policy)  # 1.0 + 0.4 > 1.0
    assert await ledger.spend(campaign_id=campaign) == pytest.approx(1.0)
    await gw.run(Capability.SERP, "q", {"q": 4}, CallContext(campaign_id=uuid4()), budget=policy)


async def test_unregistered_and_disabled_routes_are_skipped():
    routes = RouteTable.from_dict(
        {
            "serp": {
                "default": [
                    {"adapter": "missing"},
                    {"adapter": "primary", "enabled": False},
                    {"adapter": "secondary"},
                ]
            }
        }
    )
    primary, secondary = FakeAdapter("primary", default="p"), FakeAdapter("secondary", default="s")
    gw, _, _ = gateway(routes, primary, secondary)
    result = await gw.run(Capability.SERP, "q", {"q": 1})
    assert result.value == "s" and result.fallback_used and primary.calls == []


async def test_country_filter():
    routes = RouteTable.from_dict(
        {"serp": {"default": [{"adapter": "primary", "countries": ["RS"]}, {"adapter": "secondary"}]}}
    )
    primary, secondary = FakeAdapter("primary", default="p"), FakeAdapter("secondary", default="s")
    gw, _, _ = gateway(routes, primary, secondary)
    assert (await gw.run(Capability.SERP, "q", {"q": 1}, country="rs")).value == "p"
    hr = await gw.run(Capability.SERP, "q", {"q": 1}, country="hr")
    assert hr.value == "s" and not hr.fallback_used


async def test_no_route_available_chains_last_error():
    primary = FakeAdapter("primary", default=PermanentError("bad"))
    secondary = FakeAdapter("secondary", default=ValueError("adapter bug"))
    gw, ledger, _ = gateway(two_routes(), primary, secondary)
    with pytest.raises(NoRouteAvailable) as info:
        await gw.run(Capability.SERP, "q", {"q": 1})
    assert isinstance(info.value.__cause__, ValueError)
    assert [r.error_class for r in ledger.records] == ["PermanentError", "ValueError"]
    assert ledger.records[1].actual_usd is None  # unknown cost -> ledger counts the estimate

    with pytest.raises(NoRouteAvailable):
        await gw.run(Capability.LLM, "nothing_configured", {})


async def test_error_cost_and_run_id_are_recorded():
    exc = PermanentError("run failed", cost_usd=0.03, external_run_id="run-9")
    gw, ledger, _ = gateway(
        two_routes(), FakeAdapter("primary", default=exc), FakeAdapter("secondary", default=1)
    )
    await gw.run(Capability.SERP, "q", {"q": 1})
    error = ledger.records[0]
    assert (error.actual_usd, error.external_run_id) == (0.03, "run-9")


async def test_per_capability_cache_mapping_and_bad_entries():
    adapter = FakeAdapter("primary", default={"v": 1})
    serp_cache = InMemoryCache()
    gw, ledger, _ = gateway(two_routes(), adapter, cache={Capability.SERP: serp_cache})
    await gw.run(Capability.SERP, "q", {"q": 1}, cache_ttl=60)
    again = await gw.run(Capability.SERP, "q", {"q": 1}, cache_ttl=60)
    assert again.cache_hit and again.value == {"v": 1} and len(adapter.calls) == 1
    assert len(serp_cache) == 1

    def broken_revive(data, request):
        raise ValueError("stale schema")

    adapter.from_cache = broken_revive  # type: ignore[attr-defined]
    miss = await gw.run(Capability.SERP, "q", {"q": 1}, cache_ttl=60)
    assert not miss.cache_hit and len(adapter.calls) == 2
    assert [r.cache_hit for r in ledger.records] == [False, True, False]


async def test_estimate_failure_falls_through_but_budget_ledger_failure_propagates():
    class BadEstimate(FakeAdapter):
        def estimate(self, request, params):
            raise TypeError("wrong request type")

    gw, ledger, _ = gateway(two_routes(), BadEstimate("primary"), FakeAdapter("secondary", default="s"))
    result = await gw.run(Capability.SERP, "q", {"q": 1})
    assert result.value == "s" and ledger.records[0].error_class == "TypeError"

    class BrokenLedger(InMemoryLedger):
        async def spend(self, campaign_id=None, provider=None, since=None):
            raise ConnectionError("db down")

    primary = FakeAdapter("primary", default="p")
    gw = Gateway(
        two_routes(), {"primary": primary}, BrokenLedger(), budget=BudgetPolicy(campaign_cap_usd=1.0)
    )
    with pytest.raises(ConnectionError):
        await gw.run(Capability.SERP, "q", {"q": 1}, CallContext(campaign_id=uuid4()))
    assert primary.calls == [] and gw.breaker.state("primary") == "closed"
