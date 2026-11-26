"""S7 through the real gateway + OpenRouter adapter, with OpenRouter mocked by respx (no keys, no network)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
import respx

from bizhack.crawl import extract_page
from bizhack.crawl.state import Campaign
from bizhack.gateway import (
    BudgetExceeded,
    BudgetPolicy,
    CallContext,
    Gateway,
    InMemoryCache,
    InMemoryLedger,
    RouteTable,
)
from bizhack.gateway.adapters.openrouter import OpenRouterAdapter
from bizhack.qualify import OrgContext, Source, campaign_matcher, events_source, qualify_sources

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 11, 26)
ZEKA = "https://igraonica-zeka.rs"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
ORG = OrgContext(
    org_id=uuid4(), name="Igraonica Zeka", country="RS", icp="play_centre", icp_label="Play centre"
)
CAMPAIGN = Campaign(id=uuid4(), name="t", country="RS", icp_keys=["play_centre"],
                    condition_text="runs events or activities for kids or families")  # fmt: skip
MATCHER, _, _ = campaign_matcher(CAMPAIGN)


def fixture_json(name: str) -> dict[str, Any]:
    return json.loads((FIX / "qualify" / f"{name}.json").read_text())


def completion(content: str | dict[str, Any], *, cost: float = 0.0004) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return httpx.Response(
        200,
        json={
            "id": "gen-1",
            "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2100, "completion_tokens": 260, "cost": cost},
        },
    )


def zeka_sources() -> list[Source]:
    out = []
    for name, path, kind in (("home", "/", "home"), ("radionice", "/radionice", "events")):
        ex = extract_page((FIX / "crawl" / "zeka" / f"{name}.html").read_text(), ZEKA + path, region="RS",
                          ref_date=TODAY)  # fmt: skip
        out.append(Source(url=ZEKA + path, text=ex.text, kind=kind))
        if ev := events_source(ZEKA + path, ex.events):
            out.append(ev)
    return out


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
async def gw():
    async with httpx.AsyncClient() as client:
        ledger = InMemoryLedger()
        gateway = Gateway(
            RouteTable.from_yaml(), {"openrouter": OpenRouterAdapter(client, "test-key")}, ledger,
            cache=InMemoryCache(), sleep=_no_sleep,
        )  # fmt: skip
        yield gateway, ledger


def by_model(responses: dict[str, list[httpx.Response]]) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        model = json.loads(request.content)["model"]
        return responses[model].pop(0)

    return handler


async def run(gateway: Gateway, **kw: Any):
    ctx = CallContext(campaign_id=CAMPAIGN.id, org_id=ORG.org_id, stage="qualify")
    return await qualify_sources(
        ORG, zeka_sources(), matcher=MATCHER, gateway=gateway, condition_text=CAMPAIGN.condition_text,
        recency_months=12, today=TODAY, ctx=ctx, **kw,
    )  # fmt: skip


async def test_yes_on_primary_route(gw) -> None:
    gateway, ledger = gw
    with respx.mock() as router:
        route = router.post(OPENROUTER).mock(return_value=completion(fixture_json("zeka_yes")))
        outcome = await run(gateway)
    assert route.call_count == 1
    body = json.loads(route.calls[0].request.content)
    assert body["model"] == "z-ai/glm-5.3-flash"
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["reasoning"] == {"effort": "low"}  # the GLM endpoint does not allow reasoning off
    assert body["max_tokens"] == 3000  # from routes.yaml (qualify)
    assert body["messages"][-1]["content"].startswith("ORGANISATION: Igraonica Zeka")
    assert route.calls[0].request.headers["authorization"] == "Bearer test-key"
    assert outcome.route == "llm" and outcome.status == "qualified"
    assert outcome.model_id == "z-ai/glm-5.3-flash" and not outcome.escalated
    assert outcome.prompt_version == "qualify_v2"
    assert outcome.cost_usd == pytest.approx(0.0004)
    assert outcome.decision is not None and len(outcome.decision.evidence) == 3
    [rec] = ledger.records
    assert (rec.capability, rec.purpose, rec.stage, rec.status) == ("llm", "qualify", "qualify", "ok")
    assert rec.campaign_id == CAMPAIGN.id and rec.org_id == ORG.org_id


async def test_mid_confidence_escalates_to_the_escalation_route(gw) -> None:
    gateway, ledger = gw
    responses = {
        "z-ai/glm-5.3-flash": [completion(fixture_json("zeka_mid"))],
        "google/gemini-3.6-flash": [completion(fixture_json("zeka_yes"), cost=0.002)],
    }
    with respx.mock() as router:
        route = router.post(OPENROUTER).mock(side_effect=by_model(responses))
        outcome = await run(gateway)
    assert route.call_count == 2
    escalation = json.loads(route.calls[1].request.content)
    assert escalation["max_tokens"] == 4000 and escalation["reasoning"] == {"effort": "low"}
    assert outcome.escalated and outcome.model_id == "google/gemini-3.6-flash"
    assert outcome.decision is not None and outcome.decision.confidence == pytest.approx(0.94)
    assert outcome.cost_usd == pytest.approx(0.0024)
    assert [r.purpose for r in ledger.records] == ["qualify", "qualify_escalate"]


async def test_failed_quote_escalates_and_failed_escalation_keeps_primary(gw) -> None:
    gateway, _ = gw
    responses = {
        "z-ai/glm-5.3-flash": [completion(fixture_json("zeka_bad_quote"))],
        "google/gemini-3.6-flash": [httpx.Response(400, json={"error": {"message": "bad"}})],
        "anthropic/claude-haiku-5.5": [httpx.Response(400, json={"error": {"message": "bad"}})],
    }
    with respx.mock() as router:
        router.post(OPENROUTER).mock(side_effect=by_model(responses))
        outcome = await run(gateway)
    assert not outcome.escalated
    assert outcome.notes == ["escalation_failed:NoRouteAvailable"]
    assert outcome.decision is not None and outcome.decision.verdict == "yes"
    assert outcome.decision.dropped_quotes == 1


async def test_schema_failure_falls_back_to_second_model(gw) -> None:
    gateway, ledger = gw
    responses = {
        "z-ai/glm-5.3-flash": [completion("not json"), completion('{"verdict": "maybe"}')],
        "google/gemini-3.1-flash-lite": [completion(fixture_json("zeka_yes"))],
    }
    with respx.mock() as router:
        router.post(OPENROUTER).mock(side_effect=by_model(responses))
        outcome = await run(gateway, escalate=False)
    assert outcome.model_id == "google/gemini-3.1-flash-lite"
    assert [r.status for r in ledger.records] == ["error", "fallback"]


async def test_campaign_budget_blocks_before_any_request(gw) -> None:
    gateway, ledger = gw
    with respx.mock(assert_all_called=False) as router:
        route = router.post(OPENROUTER).mock(return_value=completion(fixture_json("zeka_yes")))
        with pytest.raises(BudgetExceeded):
            await run(gateway, budget=BudgetPolicy(campaign_cap_usd=0.0))
    assert route.call_count == 0
    assert [r.status for r in ledger.records] == ["budget_blocked"]


async def test_identical_bundle_hits_the_llm_cache(gw) -> None:
    gateway, ledger = gw
    with respx.mock() as router:
        route = router.post(OPENROUTER).mock(return_value=completion(fixture_json("zeka_yes")))
        first = await run(gateway)
        second = await run(gateway)
    assert route.call_count == 1
    assert second.cost_usd == 0.0 and second.decision == first.decision
    assert [r.cache_hit for r in ledger.records] == [False, True]
