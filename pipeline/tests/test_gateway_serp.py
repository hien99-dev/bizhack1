"""SERP adapters: Serper mapping, scraperlink input/output mapping, fallback and cache revival."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from bizhack.gateway import Capability, Gateway, InMemoryCache, InMemoryLedger, RouteTable
from bizhack.gateway.adapters import (
    ApifyActorAdapter,
    ApifyScraperlinkSerp,
    SerperAdapter,
    SerpRequest,
    SerpResult,
    map_scraperlink_items,
    scraperlink_input,
)

SERPER = "https://google.serper.dev/search"
SCRAPERLINK_RUNS = "https://api.apify.com/v2/acts/scraperlink~google-search-results-serp-scraper/runs"
ROUTES = RouteTable.from_yaml()  # seed: scraperlink then serper
REQ = SerpRequest(query='site:instagram.com "Dječji centar Lumi" Beograd', gl="rs", hl="sr")


class NoSleep:
    async def __call__(self, seconds: float) -> None:
        return None


@pytest.fixture
async def client():
    async with httpx.AsyncClient() as c:
        yield c


def serper_payload() -> dict:
    return {
        "searchParameters": {"q": REQ.query},
        "organic": [
            {
                "title": "Lumi (@lumi.bg)",
                "link": "https://www.instagram.com/lumi.bg/",
                "snippet": "Igraonica",
                "position": 1,
            },
            {"title": "no link row"},
            {"title": "Lumi radionice", "link": "https://www.instagram.com/p/xyz/", "position": 2},
        ],
        "credits": 1,
    }


async def test_serper_request_and_mapping(client):
    adapter = SerperAdapter(client, "serper-key")
    with respx.mock() as mock:
        route = mock.post(SERPER).mock(return_value=httpx.Response(200, json=serper_payload()))
        resp = await adapter.call(REQ, {"price_per_1k": 1.0})

    sent = route.calls.last.request
    assert sent.headers["X-API-KEY"] == "serper-key"
    assert json.loads(sent.content) == {"q": REQ.query, "num": 10, "gl": "rs", "hl": "sr"}
    assert resp.value == [
        SerpResult(
            title="Lumi (@lumi.bg)",
            link="https://www.instagram.com/lumi.bg/",
            snippet="Igraonica",
            position=1,
        ),
        SerpResult(title="Lumi radionice", link="https://www.instagram.com/p/xyz/", snippet=None, position=2),
    ]
    assert resp.cost_usd == pytest.approx(0.001)
    assert (resp.units, resp.unit_type) == (1, "credits")


def test_scraperlink_input_and_item_mapping():
    assert scraperlink_input(REQ) == {"keyword": REQ.query, "limit": "10", "country": "rs", "language": "sr"}
    nested = [
        {
            "keyword": REQ.query,
            "organic_results": [
                {"title": "A", "url": "https://a.rs", "description": "opis", "rank": 1},
                {"title": "B", "link": "https://b.rs", "snippet": "s", "position": 2},
            ],
        }
    ]
    flat = [{"title": "A", "url": "https://a.rs", "description": "opis"}, {"title": "no url"}, "junk"]
    assert [r.link for r in map_scraperlink_items(nested)] == ["https://a.rs", "https://b.rs"]
    assert map_scraperlink_items(nested)[0].snippet == "opis"
    mapped_flat = map_scraperlink_items(flat)
    assert len(mapped_flat) == 1 and mapped_flat[0].position == 1
    assert len(map_scraperlink_items(nested, limit=1)) == 1


async def test_scraperlink_via_gateway_then_cached(client):
    apify = ApifyActorAdapter(client, "t", sleep=NoSleep())
    adapters = {"apify_scraperlink_serp": ApifyScraperlinkSerp(apify), "serper": SerperAdapter(client, "k")}
    ledger = InMemoryLedger()
    gw = Gateway(ROUTES, adapters, ledger, cache=InMemoryCache(), sleep=NoSleep())
    run = {"data": {"id": "r1", "status": "SUCCEEDED", "defaultDatasetId": "d1", "usageTotalUsd": 0.0005}}
    items = [
        {"organicResults": [{"title": "Lumi", "url": "https://www.instagram.com/lumi.bg/", "position": 1}]}
    ]

    with respx.mock(assert_all_called=False) as mock:
        start = mock.post(SCRAPERLINK_RUNS).mock(return_value=httpx.Response(201, json=run))
        mock.get("https://api.apify.com/v2/datasets/d1/items").mock(
            return_value=httpx.Response(200, json=items)
        )
        serper = mock.post(SERPER).mock(return_value=httpx.Response(200, json=serper_payload()))
        first = await gw.run(Capability.SERP, "ig_profile_search", REQ, cache_ttl=86400)
        second = await gw.run(Capability.SERP, "ig_profile_search", REQ, cache_ttl=86400)

    assert json.loads(start.calls.last.request.content)["limit"] == "10"
    assert start.calls.last.request.url.params["maxTotalChargeUsd"] == "0.0200"
    assert first.value == [SerpResult(title="Lumi", link="https://www.instagram.com/lumi.bg/", position=1)]
    assert first.external_run_id == "r1" and first.cost_usd == pytest.approx(0.0005)
    assert second.cache_hit and all(isinstance(r, SerpResult) for r in second.value)
    assert start.call_count == 1 and serper.call_count == 0
    assert ledger.records[0].purpose == "ig_profile_search"  # served by the `default` serp chain
    assert (ledger.records[0].units, ledger.records[0].unit_type) == (1, "serp_pages")


async def test_scraperlink_failure_falls_back_to_serper(client):
    apify = ApifyActorAdapter(client, "t", sleep=NoSleep())
    adapters = {"apify_scraperlink_serp": ApifyScraperlinkSerp(apify), "serper": SerperAdapter(client, "k")}
    ledger = InMemoryLedger()
    gw = Gateway(ROUTES, adapters, ledger, sleep=NoSleep())
    with respx.mock() as mock:
        mock.post(SCRAPERLINK_RUNS).mock(
            return_value=httpx.Response(402, json={"error": {"type": "not-enough-usage"}})
        )
        mock.post(SERPER).mock(return_value=httpx.Response(200, json=serper_payload()))
        result = await gw.run(Capability.SERP, "xray", REQ)
    assert result.fallback_used and result.provider == "serper" and len(result.value) == 2
    assert [(r.status, r.provider) for r in ledger.records] == [("error", "apify"), ("fallback", "serper")]


def test_serp_estimates():
    assert ApifyScraperlinkSerp(None, actor_id="x").estimate(REQ, {"price_per_1k": 0.5}) == pytest.approx(
        0.0005
    )  # type: ignore[arg-type]
    assert SerperAdapter(None, "k").estimate(SerpRequest(query="q", num=20), {"price_per_1k": 1.0}) == 0.002  # type: ignore[arg-type]
