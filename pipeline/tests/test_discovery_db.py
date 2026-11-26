"""S1 + S2 against a migrated PostGIS database: run_discovery -> org / source_record / org_identifier /
contact_point / social_profile / campaign_org, the ledger, dedupe scenarios and spec persistence."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import psycopg
import pytest
import respx
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from bizhack.compile import compile_campaign_spec
from bizhack.discovery import run_discovery
from bizhack.gateway import Capability, Gateway, InMemoryLedger, PermanentError, PostgresLedger, RouteTable
from bizhack.gateway.adapters import ApifyActorAdapter, KaixMapsAdapter, MapsSearchRequest, Place
from bizhack.gateway.testing import FakeAdapter

pytestmark = pytest.mark.db

FIXTURES = Path(__file__).parent / "fixtures" / "discovery"
ITEMS = json.loads((FIXTURES / "kaix_novi_sad_play_centre.json").read_text(encoding="utf-8"))
RUN = json.loads((FIXTURES / "kaix_run_succeeded.json").read_text(encoding="utf-8"))
API = "https://api.apify.com/v2"
ROUTES = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/y"})
NS = (45.2551, 19.8451)
BG = (44.8125, 20.4612)


async def _noop(_: float) -> None:
    return None


@pytest.fixture
async def db(pg_fresh_db) -> AsyncIterator[tuple[AsyncConnectionPool, str]]:
    url = pg_fresh_db()
    pool = AsyncConnectionPool(url, min_size=1, max_size=2, open=False)
    await pool.open()
    try:
        yield pool, url
    finally:
        await pool.close()


def make_campaign(url: str, **kw: Any) -> UUID:
    row = {
        "name": "RS pilot", "country": "RS", "icp_keys": ["play_centre"],
        "condition_text": "runs events or activities for kids or families", "lead_target": 20,
        "budget_usd": 5, "areas": ["Novi Sad"], "max_places": 10, "personas": Jsonb(["owner", "head"]),
        **kw,
    }  # fmt: skip
    cols = ", ".join(row)
    with psycopg.connect(url) as conn:
        cur = conn.execute(
            f"insert into campaign ({cols}) values ({', '.join(['%s'] * len(row))}) returning id",
            list(row.values()),
        )
        return cur.fetchone()[0]  # type: ignore[index]


def q(url: str, sql: str, *args: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(url) as conn:
        return conn.execute(sql, args).fetchall()


def fake_gateway(
    outcomes: list[Any], *, est_usd: float = 0.0, cost_usd: float = 0.001
) -> tuple[Gateway, FakeAdapter]:
    fake = FakeAdapter("kaix_maps", provider="apify", capability=Capability.DISCOVERY, outcomes=outcomes,
                       default=[], est_usd=est_usd, cost_usd=cost_usd)  # fmt: skip
    return Gateway(ROUTES, {"kaix_maps": fake}, InMemoryLedger(), sleep=_noop), fake


def place(name: str, at: tuple[float, float], north_m: float = 0, **kw: Any) -> Place:
    return Place(**{"name": name, "lat": at[0] + north_m / 111_195, "lng": at[1], "country_code": "RS", **kw})


# --------------------------------------------------------------------------- end to end (real adapter, respx)


async def test_end_to_end_with_the_kaix_adapter(db) -> None:
    pool, url = db
    cid = make_campaign(url)
    async with httpx.AsyncClient() as client:
        adapter = KaixMapsAdapter(ApifyActorAdapter(client, "apify-token", sleep=_noop))
        gw = Gateway(ROUTES, {adapter.name: adapter}, PostgresLedger(pool), sleep=_noop)
        with respx.mock(assert_all_called=True) as mock:
            start = mock.post(f"{API}/acts/kaix~google-maps-places-scraper/runs").mock(
                return_value=httpx.Response(201, json=RUN)
            )
            mock.get(f"{API}/actor-runs/kaixRunFixture01").mock(return_value=httpx.Response(200, json=RUN))
            mock.get(f"{API}/datasets/kaixDatasetFixture01/items").mock(
                return_value=httpx.Response(200, json=ITEMS)
            )
            report = await run_discovery(cid, gw, pool)
            body = json.loads(start.calls[0].request.content)
            again = await run_discovery(cid, gw, pool)
    assert body["city"] == "Novi Sad" and body["country"] == "RS" and body["maxResults"] == 10
    assert body["language"] == "sr" and body["searchTerms"][0] == "играоница" and body["includeContacts"]
    assert [(r.area, r.icp, r.status, r.places) for r in report.runs] == [
        ("novi_sad", "play_centre", "ok", 10)
    ]
    assert (report.places_seen, report.orgs_created, report.campaign_orgs_added) == (10, 10, 10)
    assert report.cost_usd == pytest.approx(0.0003008919 + 10 * 0.00008, abs=1e-6)
    # second sweep: same places -> merged on PLACE_ID, nothing new
    assert (again.orgs_created, again.orgs_merged, again.campaign_orgs_added) == (0, 10, 0)
    assert q(url, "select count(*) from org")[0][0] == 10
    assert q(url, "select count(*) from source_record")[0][0] == 10  # same payload -> same row

    [org] = q(
        url,
        """select id, name_orig, script, icp_class, icp_types, site_key, has_own_domain, phones_e164, city,
                  round(st_y(geom::geometry)::numeric, 4), key_ascii_dj, prov ? 'site_key', org_kind
           from org where site_key = 'time2play.rs'""",
    )
    oid = org[0]
    assert org[1:5] == ("Time 2 Play Igraonica i Rođendaonica", "Latn", "private", ["play_centre"])
    assert org[5:9] == ("time2play.rs", True, ["+381661000006"], "Нови Сад")
    assert float(org[9]) == pytest.approx(45.2483) and org[10] == "time 2 play igraonica i rodjendaonica"
    assert org[11] is True and org[12] == "legal_entity"
    idents = dict(q(url, "select scheme, value from org_identifier where org_id = %s", oid))
    assert idents == {"PLACE_ID": "ChIJZdILQ70RW0cROQK66YgaGUw", "GMAPS_CID": "5483443196639445561",
                      "DOMAIN": "time2play.rs"}  # fmt: skip
    [sr] = q(
        url,
        "select adapter, kind, licence, payload, match_method, org_id from source_record where org_id = %s",
        oid,
    )
    assert sr[:3] == ("kaix_maps", "maps", "google-maps-derived") and sr[5] == oid
    assert sr[4] == "place_id"  # the latest resolution (the second sweep matched on PLACE_ID)
    assert sr[3]["placeId"] == "ChIJZdILQ70RW0cROQK66YgaGUw" and "photos" not in sr[3]
    assert sr[3]["_search"] == {"icp": "play_centre", "area": "novi_sad", "query": "играоница"}
    contacts = q(
        url,
        "select channel, value_norm, email_class, provenance from contact_point where org_id = %s order by 1",
        oid,
    )
    assert contacts == [("email", "kontakt.6@gmail.com", "org_freemail", "vendor:kaix"),
                        ("phone", "+381661000006", None, "vendor:kaix")]  # fmt: skip
    socials = q(
        url,
        "select platform, handle, match_method, match_score from social_profile where org_id = %s order by 1",
        oid,
    )
    assert socials == [("facebook", "time2play.igraonica", "site_link", pytest.approx(0.8)),
                       ("instagram", "time2play.igraonica", "site_link", pytest.approx(0.8))]  # fmt: skip
    rows = q(
        url,
        "select o.name_orig, co.status, co.priority, co.stratum, co.cost_usd from campaign_org co"
        " join org o on o.id = co.org_id where co.campaign_id = %s order by co.priority desc",
        cid,
    )
    assert len(rows) == 10 and {r[1] for r in rows} == {"candidate"}
    assert rows[0][0] == "Time 2 Play Igraonica i Rođendaonica" and rows[0][3] == "play_centre:fit"
    off = {r[0]: r[3] for r in rows}
    assert (
        off['PS5 Igraonica "Crash"'] == "play_centre:off"
        and off["Playground Gaming Center"] == "play_centre:off"
    )
    assert rows[-1][0] in ('PS5 Igraonica "Crash"', "Playground Gaming Center")
    assert all(float(r[4]) > 0 for r in rows)
    fb_only = q(url, "select website_url, site_key, has_own_domain from org where name_orig = %s",
                'PS5 Igraonica "Crash"')  # fmt: skip
    assert fb_only == [(None, None, False)]
    assert q(url, "select handle, match_method from social_profile where handle = 'igraonicacrash'") == [
        ("igraonicacrash", "gmaps_website")
    ]
    ledger = q(url, "select provider, adapter, capability, purpose, stage, status, units, campaign_id, "
                    "external_run_id from provider_call order by ts")  # fmt: skip
    assert len(ledger) == 2
    assert ledger[0][:6] == (
        "apify",
        "kaix_maps:kaix~google-maps-places-scraper",
        "discovery",
        "maps",
        "S1",
        "ok",
    )
    assert ledger[0][6:] == (10, cid, "kaixRunFixture01")


# --------------------------------------------------------------------------- dedupe scenarios


async def test_twins_chains_shared_phones_across_runs(db) -> None:
    pool, url = db
    cid = make_campaign(url, areas=["Novi Sad", "Beograd"], icp_keys=["play_centre", "hotel"], max_places=50)
    site = {
        "website": "https://kockica.rs/",
        "website_domain": "kockica.rs",
        "primary_type": "indoor_playground",
    }
    kockica = place("Igraonica Kockica", NS, place_id="P1", **site)
    hotel_cyr = place(
        "Хотел Војводина", NS, 1_000, place_id="P2", primary_type="hotel", phones=["021 400 0101"]
    )
    hotel_lat = place("Hotel Vojvodina", NS, 1_050, place_id="P4", primary_type="hotel")
    kids_hotel = place("Hotel Kids", NS, 3_000, place_id="P5", primary_type="hotel", categories=["Играоница"])
    branch = place(
        "Igraonica Kockica Beograd", BG, place_id="P3", **{**site, "website": "https://kockica.rs/bg"}
    )
    namesake = place("Igraonica Kockica", BG, 2_000, place_id="P6")
    call_centre = place(
        "Hotel Zvezda", BG, 500, place_id="P7", primary_type="hotel", phones=["+381 21 400 0101"]
    )
    gw, fake = fake_gateway(
        [[kockica], [hotel_cyr, hotel_lat, kids_hotel], [branch, namesake], [call_centre]]
    )
    report = await run_discovery(cid, gw, pool)
    assert [(r.area, r.icp, r.places) for r in report.runs] == [
        ("novi_sad", "play_centre", 1), ("novi_sad", "hotel", 3), ("beograd", "play_centre", 2),
        ("beograd", "hotel", 1),
    ]  # fmt: skip
    assert (report.orgs_created, report.orgs_merged, report.branches) == (5, 1, 1)
    requests = [c[0] for c in fake.calls]
    assert all(isinstance(r, MapsSearchRequest) for r in requests)
    assert [r.city for r in requests] == ["Novi Sad", "Novi Sad", "Belgrade", "Belgrade"]
    assert requests[1].search_terms == ("хотел", "hotel", "szálloda")

    def org_of(place_id: str) -> UUID:
        return q(url, "select org_id from org_identifier where scheme = 'PLACE_ID' and value = %s", place_id)[
            0
        ][0]

    assert org_of("P2") == org_of("P4")  # Cyrillic / Latin twins
    [(kind, parent, site)] = q(
        url, "select org_kind, parent_org_id, site_key from org where id = %s", org_of("P3")
    )
    assert (kind, parent, site) == ("location", org_of("P1"), "kockica.rs")
    assert q(url, "select org_id from org_identifier where scheme = 'DOMAIN'") == [(org_of("P1"),)]
    assert len({org_of(p) for p in ("P1", "P3", "P6")}) == 3  # namesake in Belgrade: name alone never merges
    assert org_of("P7") != org_of("P2")  # same phone, other place and name
    [(types,)] = q(url, "select icp_types from org where id = %s", org_of("P5"))
    assert types == ["hotel", "play_centre"]
    [(name, latn, script)] = q(
        url, "select name_orig, name_latn, script from org where id = %s", org_of("P2")
    )
    assert (name, latn, script) == ("Хотел Војводина", "Hotel Vojvodina", "Cyrl")
    methods = dict(q(url, "select source_key, match_method from source_record"))
    assert methods["P4"] == "name+geo" and methods["P3"] == "chain:site_key" and methods["P6"] == "new"
    assert q(url, "select count(*) from campaign_org where campaign_id = %s", cid)[0][0] == 6


async def test_budget_fallback_and_whole_country(db) -> None:
    pool, url = db
    for budget_usd in (0, 0.01):  # 0 = spend nothing (never "uncapped"); 0.01 < the 0.02 estimate
        poor = make_campaign(url, budget_usd=budget_usd)
        gw, fake = fake_gateway([[place("X", NS)]], est_usd=0.02)
        report = await run_discovery(poor, gw, pool)
        assert report.stopped == "budget" and report.runs[0].status == "budget_blocked" and fake.calls == []

    cid = make_campaign(url)
    failed = PermanentError("apify run r1 ended FAILED", cost_usd=0.00005, external_run_id="r1")
    gw, fake = fake_gateway([failed, [place("Igraonica Y", NS, place_id="Y1")]])
    report = await run_discovery(cid, gw, pool)
    assert [r.status for r in report.runs] == ["fallback"] and report.orgs_created == 1
    assert report.cost_usd == pytest.approx(0.001 + 0.00005)  # the failed boundary run is counted
    first, second = (c[0] for c in fake.calls)
    assert first.city == "Novi Sad" and second.location == "Novi Sad, Serbia" and second.radius_km == 10

    country = make_campaign(url, areas=[], max_places=None)
    gw, fake = fake_gateway(
        [
            [
                place("  ", BG, place_id="BAD"),
                place("Igraonica Z", BG, place_id="Z1"),
                place("Foreign", NS, country_code="HU"),
            ]
        ]
    )
    report = await run_discovery(country, gw, pool, max_places_total=30)
    req = fake.calls[0][0]
    assert (req.country, req.city, req.max_results) == ("RS", None, 30)
    assert report.runs[0].area == "rs" and report.places_skipped == 1 and report.orgs_created == 1
    # a record the schema rejects (blank name) is counted and skipped; the rest of the paid run is kept
    assert report.places_failed == 1 and report.errors[0].startswith("BAD: CheckViolation")


async def test_spec_versions_and_plan_from_spec(db) -> None:
    pool, url = db
    cid = make_campaign(url, areas=[], max_places=None)
    v1 = await compile_campaign_spec(cid, pool, areas=["Beograd"], max_places=7)
    v2 = await compile_campaign_spec(cid, pool, areas=["Beograd"], max_places=7)
    assert (v1["version"], v2["version"]) == (1, 2)
    assert q(url, "select current_spec_version from campaign where id = %s", cid) == [(2,)]
    [(lexicon, feas, compiled_by)] = q(
        url,
        "select lexicon, feasibility, compiled_by from campaign_spec where campaign_id = %s and version = 2",
        cid,
    )
    assert lexicon["compiled"]["terms"] and feas["discovery"]["areas"][0]["key"] == "beograd"
    assert compiled_by.startswith("bizhack.compile/1")
    gw, fake = fake_gateway([[place("Igraonica B", BG, place_id="B1")]])
    report = await run_discovery(cid, gw, pool)  # the plan comes from spec v2, not the empty campaign
    req = fake.calls[0][0]
    assert (req.city, req.max_results) == ("Belgrade", 7) and report.runs[0].area == "beograd"
    with pytest.raises(LookupError):
        await compile_campaign_spec(UUID(int=0), pool)
