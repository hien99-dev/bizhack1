"""KaixMapsAdapter: request -> actor input, dataset items -> Place, run lifecycle and cost (respx)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import respx
from pydantic import ValidationError

from bizhack.gateway import CallContext, Capability, Gateway, InMemoryLedger, RouteTable
from bizhack.gateway.adapters import ApifyActorAdapter, KaixMapsAdapter, MapsSearchRequest, Place
from bizhack.gateway.adapters.kaix import kaix_input, map_kaix_item, map_kaix_items, ppe_cost
from bizhack.gateway.factory import build_adapters
from bizhack.gateway.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures" / "discovery"
ITEMS = json.loads((FIXTURES / "kaix_novi_sad_play_centre.json").read_text(encoding="utf-8"))
RUN = json.loads((FIXTURES / "kaix_run_succeeded.json").read_text(encoding="utf-8"))
API = "https://api.apify.com/v2"
RUNS_URL = f"{API}/acts/kaix~google-maps-places-scraper/runs"
ROUTES = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/y"})
TERMS = ("играоница", "igraonica")


class Sleeps(list):
    async def __call__(self, seconds: float) -> None:
        self.append(seconds)


def req(**kw) -> MapsSearchRequest:
    return MapsSearchRequest(**{"search_terms": TERMS, "country": "RS", "city": "Novi Sad", **kw})


# --------------------------------------------------------------------------- request -> input


def test_boundary_input_uses_documented_keys() -> None:
    run_input = kaix_input(req(language="sr", max_results=10))
    assert run_input == {
        "searchTerms": ["играоница", "igraonica"],
        "maxResults": 10,
        "language": "sr",
        "includeContacts": True,
        "skipClosedPlaces": True,
        "country": "RS",
        "city": "Novi Sad",
    }


def test_other_area_modes_and_filters() -> None:
    loc = kaix_input(
        MapsSearchRequest(search_terms=("hotel",), location="Novi Sad, Serbia", radius_km=8, max_results=5)
    )
    assert loc["location"] == "Novi Sad, Serbia" and loc["radius"] == 8 and loc["radiusUnit"] == "km"
    assert "country" not in loc
    point = kaix_input(MapsSearchRequest(search_terms=("hotel",), latitude=45.25, longitude=19.84))
    assert (point["latitude"], point["longitude"]) == (45.25, 19.84)
    poly = {"type": "Point", "coordinates": [19.84, 45.25], "radiusKm": 3}
    shaped = kaix_input(MapsSearchRequest(search_terms=("hotel",), polygon=poly, radius_km=5))
    assert shaped["customGeolocation"] == poly and "radius" not in shaped
    country = kaix_input(MapsSearchRequest(search_terms=("hotel",), country="RS"))
    assert country["country"] == "RS" and "city" not in country
    filtered = kaix_input(
        req(website_filter="withWebsite", title_match="contains", category_filters=("Hotel",), min_rating=4)
    )
    assert filtered["websiteFilter"] == "withWebsite" and filtered["titleMatch"] == "contains"
    assert filtered["categoryFilters"] == ["Hotel"] and filtered["minRating"] == 4


@pytest.mark.parametrize(
    "kw",
    [
        {"search_terms": ()},
        {"search_terms": ("  ",)},
        {"search_terms": ("x",)},  # no area at all
        {"search_terms": ("x",), "city": "Novi Sad"},  # boundary without country
        {"search_terms": ("x",), "latitude": 45.0},
        {"search_terms": ("x",), "country": "RS", "max_results": 0},
        {"search_terms": ("x",), "polygon": {"type": "LineString"}},
    ],
)
def test_invalid_requests(kw: dict) -> None:
    with pytest.raises(ValidationError):
        MapsSearchRequest(**kw)


def test_terms_are_deduplicated() -> None:
    assert req(search_terms=(" hotel", "hotel", "хотел")).search_terms == ("hotel", "хотел")


# --------------------------------------------------------------------------- items -> Place


def test_live_items_map_to_places() -> None:
    places = map_kaix_items(ITEMS)
    assert len(places) == 10
    t2p = next(p for p in places if p.name.startswith("Time 2 Play"))
    assert t2p.place_id == "ChIJZdILQ70RW0cROQK66YgaGUw" and t2p.cid == "5483443196639445561"
    assert t2p.categories[0] == "Игралиште у затвореном" and t2p.primary_type == "indoor_playground"
    assert t2p.city == "Нови Сад" and t2p.country_code == "RS"
    assert t2p.lat == pytest.approx(45.2482857) and t2p.lng == pytest.approx(19.8000321)
    assert t2p.phone == "+381 66 1000006" and t2p.phones[0] == "+381 66 1000006"
    assert t2p.website == "https://time2play.rs/" and t2p.website_domain == "time2play.rs"
    assert t2p.emails == ["kontakt.6@gmail.com"]
    assert t2p.socials == [
        "https://www.instagram.com/time2play.igraonica",
        "https://www.facebook.com/time2play.igraonica",
    ]
    assert t2p.contacts_status == "scraped" and t2p.matched_query == "играоница"
    assert t2p.rating == 4.6 and t2p.reviews_count == 519 and t2p.business_status == "OPERATIONAL"
    assert "photos" not in t2p.raw and t2p.raw["placeId"] == t2p.place_id
    fb_only = next(p for p in places if "Crash" in p.name)
    assert (
        fb_only.website == "http://www.facebook.com/igraonicacrash/" and fb_only.contacts_status == "skipped"
    )
    no_site = next(p for p in places if p.name == "Igraonica Lounge and Play")
    assert no_site.website is None and no_site.contacts_status == "no_website" and no_site.emails == []


def test_mapping_is_defensive() -> None:
    assert map_kaix_item({"title": "  "}) is None
    place = map_kaix_item(
        {"title": "X", "rating": "n/a", "reviewCount": None, "emails": None, "socialProfiles": None,
         "categories": ["A", "A", None], "countryCode": "rs", "isChain": "yes"}
    )  # fmt: skip
    assert place is not None and place.rating is None and place.emails == [] and place.socials == []
    assert place.categories == ["A"] and place.country_code == "RS" and place.is_chain is None
    dupes = map_kaix_items([ITEMS[0], ITEMS[0], "junk", {"no": "title"}])
    assert len(dupes) == 1


def test_whatsapp_links_are_not_profiles() -> None:
    place = map_kaix_item(
        {"title": "X", "socialProfiles": {"whatsapp": ["https://wa.me/381"], "tiktok": ["t"]}}
    )
    assert place is not None and place.socials == ["t"]


# --------------------------------------------------------------------------- estimate / cap / cost


def test_estimate_and_charge_cap() -> None:
    adapter = KaixMapsAdapter(ApifyActorAdapter(httpx.AsyncClient(), "t"))
    params = ROUTES.resolve("discovery", "maps")[0].params
    est = adapter.estimate(req(max_results=100), params)
    assert est == pytest.approx(0.002 + 100 * 0.00018)
    assert adapter.charge_cap(req(max_results=100), params) == pytest.approx(est * 1.5)
    assert adapter.charge_cap(req(max_results=100, max_charge_usd=0.05), params) == 0.05
    assert adapter.charge_cap(req(), {"max_total_charge_usd": 0.2}) == 0.2


def test_ppe_cost_adds_uncharged_places() -> None:
    from bizhack.gateway.adapters.apify import ApifyRun

    run = ApifyRun("r", "SUCCEEDED", "d", 0.0003)
    # chargedEventCounts lags: 0 places charged at SUCCEEDED -> add 10 x price
    assert ppe_cost(run, RUN["data"], event="apify-default-dataset-item", items=10, price_per_item=0.00008,
                    fallback_usd=1) == pytest.approx(0.0003008919 + 0.0008)  # fmt: skip
    settled = {"usageTotalUsd": 0.000968, "chargedEventCounts": {"apify-default-dataset-item": 10}}
    assert ppe_cost(run, settled, event="apify-default-dataset-item", items=10, price_per_item=0.00008,
                    fallback_usd=1) == pytest.approx(0.000968)  # fmt: skip
    assert ppe_cost(ApifyRun("r", "SUCCEEDED", "d", None), None, event="e", items=3, price_per_item=1,
                    fallback_usd=0.5) == 0.5  # fmt: skip


# --------------------------------------------------------------------------- lifecycle through the gateway


async def test_run_lifecycle_through_gateway_with_ledger() -> None:
    sleeps = Sleeps()
    async with httpx.AsyncClient() as client:
        adapter = KaixMapsAdapter(ApifyActorAdapter(client, "apify-token", sleep=sleeps, poll_interval_s=2))
        ledger = InMemoryLedger()
        gw = Gateway(ROUTES, {adapter.name: adapter}, ledger, sleep=sleeps)
        ctx = CallContext(campaign_id=uuid4(), stage="S1")
        running = {"data": {**RUN["data"], "status": "RUNNING", "usageTotalUsd": 0.0001}}
        with respx.mock(assert_all_called=True) as mock:
            start = mock.post(RUNS_URL).mock(return_value=httpx.Response(201, json=running))
            poll = mock.get(f"{API}/actor-runs/kaixRunFixture01").mock(
                side_effect=[
                    httpx.Response(200, json=running),
                    httpx.Response(200, json=RUN),  # SUCCEEDED (collect)
                    httpx.Response(200, json=RUN),  # run payload for chargedEventCounts
                ]
            )
            mock.get(f"{API}/datasets/kaixDatasetFixture01/items").mock(
                return_value=httpx.Response(200, json=ITEMS)
            )
            res = await gw.run(
                Capability.DISCOVERY, "maps", req(language="sr", max_results=10), ctx, country="rs"
            )
    assert [type(p) for p in res.value] == [Place] * 10
    assert res.adapter == "kaix_maps" and res.route_key == "kaix_maps:kaix~google-maps-places-scraper"
    assert res.external_run_id == "kaixRunFixture01"
    assert res.cost_usd == pytest.approx(0.0003008919 + 10 * 0.00008)
    sent = start.calls[0].request
    body = json.loads(sent.content)
    assert body["searchTerms"] == list(TERMS) and body["maxResults"] == 10 and body["city"] == "Novi Sad"
    query = dict(sent.url.params)
    assert query["memory"] == "1024" and query["timeout"] == "1800"
    assert float(query["maxTotalChargeUsd"]) == pytest.approx((0.002 + 10 * 0.00018) * 1.5, abs=1e-4)
    assert sent.headers["Authorization"] == "Bearer apify-token"
    assert poll.call_count == 3
    [row] = ledger.records
    assert (row.provider, row.capability, row.purpose, row.stage, row.status) == (
        "apify", "discovery", "maps", "S1", "ok",
    )  # fmt: skip
    assert row.units == 10 and row.unit_type == "places" and row.external_run_id == "kaixRunFixture01"
    assert row.actual_usd == pytest.approx(res.cost_usd)


async def test_failed_run_is_never_rerun() -> None:
    async with httpx.AsyncClient() as client:
        adapter = KaixMapsAdapter(ApifyActorAdapter(client, "t", sleep=Sleeps()))
        ledger = InMemoryLedger()
        gw = Gateway(ROUTES, {adapter.name: adapter}, ledger, sleep=Sleeps())
        failed = {"data": {**RUN["data"], "status": "FAILED"}}
        with respx.mock() as mock:
            start = mock.post(RUNS_URL).mock(return_value=httpx.Response(201, json=failed))
            from bizhack.gateway import NoRouteAvailable

            with pytest.raises(NoRouteAvailable, match="ended FAILED"):
                await gw.run(Capability.DISCOVERY, "maps", req(), CallContext())
    assert start.call_count == 1
    assert ledger.records[0].status == "error" and ledger.records[0].external_run_id == "kaixRunFixture01"


async def test_cost_falls_back_when_the_run_payload_is_unreadable() -> None:
    async with httpx.AsyncClient() as client:
        adapter = KaixMapsAdapter(ApifyActorAdapter(client, "t", sleep=Sleeps()))
        no_usage = {"data": {**RUN["data"], "usageTotalUsd": None}}
        with respx.mock() as mock:
            mock.post(RUNS_URL).mock(return_value=httpx.Response(201, json=no_usage))
            mock.get(f"{API}/actor-runs/kaixRunFixture01").mock(return_value=httpx.Response(500))
            mock.get(f"{API}/datasets/kaixDatasetFixture01/items").mock(
                return_value=httpx.Response(200, json=ITEMS[:2])
            )
            resp = await adapter.call(req(max_results=2), {"price_per_run": 0.001})
    assert len(resp.value) == 2 and resp.unit_type == "places"
    assert resp.cost_usd == pytest.approx(0.001 + 2 * (0.00008 + 0.0001))


def test_cache_roundtrip_and_factory() -> None:
    adapter = KaixMapsAdapter(ApifyActorAdapter(httpx.AsyncClient(), "t"))
    places = map_kaix_items(ITEMS)
    back = adapter.from_cache([p.model_dump(mode="json") for p in places], req())
    assert back == places
    built = build_adapters(Settings(_env_file=None, apify_token="tok"), httpx.AsyncClient())
    assert built["kaix_maps"].capability == Capability.DISCOVERY
    assert built["kaix_maps"]._apify.max_polls == 360
    assert ROUTES.resolve("discovery", "maps", country="rs")[0].adapter == "kaix_maps"
