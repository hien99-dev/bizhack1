"""Gateway + OpenRouter adapter: happy path, repair, fallback, retries, budget, cache."""

from __future__ import annotations

import json
from uuid import uuid4

import httpx
import pytest
import respx
from pydantic import BaseModel

from bizhack.gateway import (
    BudgetExceeded,
    BudgetPolicy,
    CallContext,
    Capability,
    Gateway,
    InMemoryCache,
    InMemoryLedger,
    NoRouteAvailable,
    ProviderCallRecord,
    RouteTable,
)
from bizhack.gateway.adapters import LLMRequest, OpenRouterAdapter, strict_json_schema

URL = "https://openrouter.ai/api/v1/chat/completions"
GLM = "z-ai/glm-5.3-flash"
GEMINI = "google/gemini-3.1-flash-lite"

ROUTES = RouteTable.from_dict(
    {
        "llm": {
            "qualify": [
                {
                    "adapter": "openrouter",
                    "params": {
                        "model": GLM,
                        "price_in": 0.12,
                        "price_out": 0.38,
                        "reasoning": {"enabled": False},
                        "provider": {
                            "only": ["novita", "parasail"],
                            "quantizations": ["fp8", "bf16"],
                            "require_parameters": True,
                            "data_collection": "deny",
                        },
                    },
                },
                {"adapter": "openrouter", "params": {"model": GEMINI, "price_in": 0.25, "price_out": 1.5}},
            ]
        }
    }
)


class Verdict(BaseModel):
    verdict: str
    confidence: float
    quotes: list[str] = []


GOOD = json.dumps({"verdict": "yes", "confidence": 0.9, "quotes": ["radionice za djecu"]})


def completion(
    content: str | None,
    *,
    cost: float | None = 0.0004,
    prompt_tokens: int = 1000,
    completion_tokens: int = 100,
) -> httpx.Response:
    usage: dict[str, object] = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
    if cost is not None:
        usage["cost"] = cost
    return httpx.Response(
        200,
        json={
            "id": "gen-1",
            "choices": [
                {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}
            ],
            "usage": usage,
        },
    )


def llm_request() -> LLMRequest:
    return LLMRequest(
        messages=[
            {"role": "system", "content": "Classify the organisation."},
            {"role": "user", "content": "Muzej grada Zagreba: radionice za djecu, 12.10.2026."},
        ],
        schema_model=Verdict,
        max_tokens=300,
    )


@pytest.fixture
async def client():
    async with httpx.AsyncClient() as c:
        yield c


def make_gateway(client: httpx.AsyncClient, **kwargs):
    ledger = kwargs.pop("ledger", None) or InMemoryLedger()
    sleeps: list[float] = []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    gw = Gateway(ROUTES, {"openrouter": OpenRouterAdapter(client, "test-key")}, ledger, sleep=sleep, **kwargs)
    return gw, ledger, sleeps


def model_of(request: httpx.Request) -> str:
    return json.loads(request.content)["model"]


async def test_happy_path_body_and_usage_cost_ledger(client):
    gw, ledger, _ = make_gateway(client)
    ctx = CallContext(campaign_id=uuid4(), org_id=uuid4(), stage="S7")
    with respx.mock() as mock:
        route = mock.post(URL).mock(return_value=completion(GOOD, cost=0.00042))
        result = await gw.run(Capability.LLM, "qualify", llm_request(), ctx)

    assert isinstance(result.value, Verdict) and result.value.verdict == "yes"
    assert result.cost_usd == pytest.approx(0.00042)
    assert (result.provider, result.adapter, result.route_key) == (
        "openrouter",
        "openrouter",
        f"openrouter:{GLM}",
    )
    assert not result.fallback_used and not result.cache_hit

    sent = route.calls.last.request
    assert sent.headers["Authorization"] == "Bearer test-key"
    body = json.loads(sent.content)
    assert body["model"] == GLM
    assert body["temperature"] == 0
    assert body["max_tokens"] == 300
    assert body["reasoning"] == {"enabled": False}
    assert body["usage"] == {"include": True}
    assert body["provider"]["quantizations"] == ["fp8", "bf16"]
    assert body["provider"]["data_collection"] == "deny"
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["name"] == "Verdict" and fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"]["additionalProperties"] is False
    assert set(fmt["json_schema"]["schema"]["required"]) == {"verdict", "confidence", "quotes"}

    [rec] = ledger.records
    assert rec.status == "ok" and not rec.cache_hit
    assert rec.actual_usd == pytest.approx(0.00042) and rec.est_usd > 0
    assert (rec.units, rec.unit_type) == (1100, "tokens")
    assert (rec.provider, rec.adapter, rec.adapter_version) == ("openrouter", f"openrouter:{GLM}", "1")
    assert (rec.capability, rec.purpose, rec.stage) == ("llm", "qualify", "S7")
    assert (rec.campaign_id, rec.org_id) == (ctx.campaign_id, ctx.org_id)
    assert len(rec.request_hash) == 64
    assert await ledger.spend(campaign_id=ctx.campaign_id) == pytest.approx(0.00042)


async def test_cost_falls_back_to_token_prices_without_usage_cost(client):
    gw, ledger, _ = make_gateway(client)
    with respx.mock() as mock:
        mock.post(URL).mock(
            return_value=completion(GOOD, cost=None, prompt_tokens=1_000_000, completion_tokens=0)
        )
        result = await gw.run(Capability.LLM, "qualify", llm_request())
    assert result.cost_usd == pytest.approx(0.12)
    assert ledger.records[0].actual_usd == pytest.approx(0.12)


async def test_schema_repair_retry_succeeds(client):
    gw, ledger, _ = make_gateway(client)
    with respx.mock() as mock:
        route = mock.post(URL).mock(
            side_effect=[completion('{"verdict": "yes"}', cost=0.0003), completion(GOOD, cost=0.0002)]
        )
        result = await gw.run(Capability.LLM, "qualify", llm_request())

    assert result.value.confidence == 0.9
    assert not result.fallback_used
    assert route.call_count == 2
    repair_messages = json.loads(route.calls[1].request.content)["messages"]
    assert len(repair_messages) == 4
    assert repair_messages[2] == {"role": "assistant", "content": '{"verdict": "yes"}'}
    assert repair_messages[3]["role"] == "user" and "confidence" in repair_messages[3]["content"]
    [rec] = ledger.records
    assert rec.status == "ok" and rec.actual_usd == pytest.approx(0.0005)


async def test_code_fenced_json_is_accepted(client):
    gw, _, _ = make_gateway(client)
    with respx.mock() as mock:
        route = mock.post(URL).mock(return_value=completion(f"```json\n{GOOD}\n```"))
        result = await gw.run(Capability.LLM, "qualify", llm_request())
    assert result.value.verdict == "yes" and route.call_count == 1


async def test_schema_failure_falls_back_to_second_model(client):
    gw, ledger, _ = make_gateway(client)

    def reply(request: httpx.Request) -> httpx.Response:
        return (
            completion("not json at all", cost=0.0001)
            if model_of(request) == GLM
            else completion(GOOD, cost=0.002)
        )

    with respx.mock() as mock:
        route = mock.post(URL).mock(side_effect=reply)
        result = await gw.run(Capability.LLM, "qualify", llm_request())

    assert result.fallback_used and result.route_key == f"openrouter:{GEMINI}"
    assert result.value.verdict == "yes"
    assert [model_of(c.request) for c in route.calls] == [GLM, GLM, GEMINI]
    error, ok = ledger.records
    assert (error.status, error.error_class) == ("error", "SchemaError")
    assert error.actual_usd == pytest.approx(0.0002)  # both GLM attempts were paid
    assert (ok.status, ok.adapter, ok.actual_usd) == (
        "fallback",
        f"openrouter:{GEMINI}",
        pytest.approx(0.002),
    )
    assert error.request_hash == ok.request_hash


async def test_429_and_503_are_retried_then_succeed(client):
    gw, ledger, sleeps = make_gateway(client)
    with respx.mock() as mock:
        route = mock.post(URL).mock(
            side_effect=[
                httpx.Response(
                    429, headers={"Retry-After": "2"}, json={"error": {"message": "rate limited"}}
                ),
                httpx.Response(503, text="upstream unavailable"),
                completion(GOOD),
            ]
        )
        result = await gw.run(Capability.LLM, "qualify", llm_request())

    assert route.call_count == 3 and not result.fallback_used
    assert sleeps[0] == 2.0  # Retry-After honoured
    assert len(sleeps) == 2 and 0 < sleeps[1] <= 20
    assert [r.status for r in ledger.records] == ["ok"]


async def test_exhausted_transient_errors_fall_through(client):
    gw, ledger, sleeps = make_gateway(client)

    def reply(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500) if model_of(request) == GLM else completion(GOOD)

    with respx.mock() as mock:
        route = mock.post(URL).mock(side_effect=reply)
        result = await gw.run(Capability.LLM, "qualify", llm_request())

    assert [model_of(c.request) for c in route.calls] == [GLM] * 4 + [GEMINI]
    assert len(sleeps) == 3 and result.fallback_used
    error = ledger.records[0]
    assert (error.status, error.error_class, error.actual_usd) == ("error", "TransientError", 0.0)


async def test_permanent_4xx_is_not_retried(client):
    gw, ledger, sleeps = make_gateway(client)

    def reply(request: httpx.Request) -> httpx.Response:
        if model_of(request) == GLM:
            return httpx.Response(400, json={"error": {"code": 400, "message": "bad schema"}})
        return completion(GOOD)

    with respx.mock() as mock:
        route = mock.post(URL).mock(side_effect=reply)
        result = await gw.run(Capability.LLM, "qualify", llm_request())

    assert [model_of(c.request) for c in route.calls] == [GLM, GEMINI]
    assert sleeps == [] and result.fallback_used
    assert ledger.records[0].error_class == "PermanentError"


async def test_all_routes_failing_raises_no_route(client):
    gw, ledger, _ = make_gateway(client)
    with respx.mock() as mock:
        mock.post(URL).mock(return_value=httpx.Response(401, json={"error": {"message": "no auth"}}))
        with pytest.raises(NoRouteAvailable) as info:
            await gw.run(Capability.LLM, "qualify", llm_request())
    assert [key for key, _ in info.value.attempts] == [f"openrouter:{GLM}", f"openrouter:{GEMINI}"]
    assert [r.status for r in ledger.records] == ["error", "error"]


async def test_budget_exceeded_blocks_before_http(client):
    campaign = uuid4()
    ledger = InMemoryLedger()
    await ledger.record(
        ProviderCallRecord(
            provider="openrouter",
            adapter="openrouter:x",
            adapter_version="1",
            capability="llm",
            purpose="qualify",
            campaign_id=campaign,
            request_hash="h",
            status="ok",
            actual_usd=0.01,
        )
    )
    gw, _, _ = make_gateway(client, ledger=ledger, budget=BudgetPolicy(campaign_cap_usd=0.01))
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(URL).mock(return_value=completion(GOOD))
        with pytest.raises(BudgetExceeded) as info:
            await gw.run(Capability.LLM, "qualify", llm_request(), CallContext(campaign_id=campaign))

    assert route.call_count == 0
    assert info.value.scope == "campaign"
    blocked = ledger.records[-1]
    assert (blocked.status, blocked.actual_usd, blocked.campaign_id) == ("budget_blocked", 0.0, campaign)
    assert blocked.est_usd > 0
    assert len(ledger.records) == 2  # campaign cap stops the whole chain
    assert await ledger.spend(campaign_id=campaign) == pytest.approx(0.01)  # blocked rows cost nothing


async def test_provider_daily_cap_blocks_every_openrouter_route(client):
    gw, ledger, _ = make_gateway(client, budget=BudgetPolicy(provider_daily_caps={"openrouter": 0.0}))
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(URL).mock(return_value=completion(GOOD))
        with pytest.raises(BudgetExceeded) as info:
            await gw.run(Capability.LLM, "qualify", llm_request())
    assert info.value.scope == "provider_daily" and route.call_count == 0
    assert [r.status for r in ledger.records] == ["budget_blocked", "budget_blocked"]


async def test_cache_hit_skips_http_and_records_cache_hit(client):
    gw, ledger, _ = make_gateway(client, cache=InMemoryCache())
    with respx.mock() as mock:
        route = mock.post(URL).mock(return_value=completion(GOOD, cost=0.0004))
        first = await gw.run(Capability.LLM, "qualify", llm_request(), cache_ttl=3600)
        second = await gw.run(Capability.LLM, "qualify", llm_request(), cache_ttl=3600)
        assert route.call_count == 1
        await gw.run(Capability.LLM, "qualify", llm_request())  # cache_ttl=None: no caching
        assert route.call_count == 2

    assert not first.cache_hit and second.cache_hit
    assert isinstance(second.value, Verdict) and second.value == first.value
    assert second.cost_usd == 0.0
    hit = ledger.records[1]
    assert hit.cache_hit and hit.status == "ok" and hit.actual_usd == 0.0
    assert hit.request_hash == ledger.records[0].request_hash


def test_estimate_uses_chars_and_prices(client):
    adapter = OpenRouterAdapter(client, "k")
    req = LLMRequest(
        messages=[{"role": "user", "content": "x" * 3500}], json_schema={"type": "object"}, max_tokens=0
    )
    est = adapter.estimate(req, {"price_in": 1.0, "price_out": 0.0})
    assert est == pytest.approx((3500 + len('{"type": "object"}')) / 3.5 / 1e6)


def test_strict_schema_inlines_defs_and_closes_objects():
    class Evidence(BaseModel):
        url: str
        quote: str | None = None

    class Result(BaseModel):
        evidence: list[Evidence]
        best: Evidence | None = None

    schema = strict_json_schema(Result.model_json_schema())
    assert "$defs" not in json.dumps(schema) and "$ref" not in json.dumps(schema)
    item = schema["properties"]["evidence"]["items"]
    assert item["additionalProperties"] is False and item["required"] == ["url", "quote"]
    assert "default" not in schema["properties"]["best"]
    assert schema["required"] == ["evidence", "best"]


def test_llm_request_requires_exactly_one_schema():
    with pytest.raises(ValueError):
        LLMRequest(messages=[])
    with pytest.raises(ValueError):
        LLMRequest(messages=[], schema_model=Verdict, json_schema={"type": "object"})
