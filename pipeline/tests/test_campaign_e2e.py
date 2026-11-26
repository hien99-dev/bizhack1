"""Offline end to end: bizhack.campaign.run_campaign on a migrated throwaway database.

Every external call is mocked with respx at the HTTP level, through the real adapters and the real
Gateway (ledger rows in provider_call, LLM cache in llm_cache):

- Apify kaix/google-maps-places-scraper: run start + poll + dataset (one run per area x ICP);
- Apify apify/instagram-profile-scraper: run + dataset;
- OpenRouter chat completions: qualify verdicts and people extraction (fixture JSON);
- the orgs' websites: fixture HTML (robots.txt, sitemap, pages); MX via a fake resolver.

Checks campaign_org statuses, verdicts with verified quotes, persons, contact tiers, leads, the
ledger + spend, the CSV export, resumability (a re-run makes no new paid call), a mid-run budget
stop + resume after raising the budget, the command-worker path (campaign.start / compile) and
the CLI.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import psycopg
import pytest
import respx
import structlog
from psycopg_pool import AsyncConnectionPool
from typer.testing import CliRunner

from bizhack.campaign import repo
from bizhack.campaign.runner import RunConfig, run_campaign
from bizhack.campaign.runtime import Runtime
from bizhack.commands import CommandWorker, enqueue
from bizhack.commands import handlers as command_handlers
from bizhack.email.mx import MxInfo
from bizhack.gateway import Gateway, PostgresCache, PostgresLedger, RouteTable, Settings
from bizhack.gateway.adapters import ApifyActorAdapter, InstagramProfileAdapter, KaixMapsAdapter
from bizhack.gateway.adapters.openrouter import OpenRouterAdapter
from bizhack.gateway.types import Capability
from bizhack.leads import EXPORT_COLUMNS, export_leads_csv

pytestmark = pytest.mark.db

FIX = Path(__file__).parent / "fixtures"
API = "https://api.apify.com/v2"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
TODAY = date(2026, 11, 26)
ZEKA = "https://igraonica-zeka.rs"
DUNAV = "https://hoteldunavskicvet.rs"
T2P = "https://time2play.rs"
CONDITION = "runs events or activities for kids or families"
PERSONAS = ["owner", "head", "manager", "marketing_pr", "sales", "program_events", "playroom_manager"]

KAIX_ITEMS = json.loads((FIX / "discovery" / "kaix_novi_sad_play_centre.json").read_text(encoding="utf-8"))
KAIX_RUN = json.loads((FIX / "discovery" / "kaix_run_succeeded.json").read_text(encoding="utf-8"))
IG_ITEMS = json.loads((FIX / "social" / "ig_profiles_novi_sad.json").read_text(encoding="utf-8"))
IG_RUN = json.loads((FIX / "social" / "ig_run_succeeded.json").read_text(encoding="utf-8"))

IG_POST = "https://www.instagram.com/p/T2pRadionica1/"
IG_CAPTION = "Ove subote radionica pravljenja maski za decu od 4 do 10 godina! Prijave u DM."
IG_BIO = "🎈 Igraonica i rođendaonica\nVlasnica: Jelena Kovač\n📞 Info & rezervacije: 066 1000006"


def _item(title: str) -> dict[str, Any]:
    return copy.deepcopy(next(i for i in KAIX_ITEMS if i["title"] == title))


def play_items() -> list[dict[str, Any]]:
    """Novi Sad play-centre sweep: Zeka (a real site), Time 2 Play (site down, Instagram), a venue with
    no website, and a Facebook-only gaming room."""
    zeka = _item("Cosmoplay igraonica i rodjendaonica")
    zeka.update(
        placeId="ChIJZekaFixture000000001", cid="1000000000000000001", dataId="0x0:0x1",
        title="Igraonica Zeka", website=f"{ZEKA}/", websiteDomain="igraonica-zeka.rs",
        phone="021 4567890", phoneIntl="+381 21 4567890", phone2=None, phoneIntl2=None,
        emails=["info@igraonica-zeka.rs"], latitude=45.2501, longitude=19.8370, rank=1,
        googleMapsUri="https://maps.google.com/?cid=1000000000000000001",
    )  # fmt: skip
    return [
        zeka,
        _item("Time 2 Play Igraonica i Rođendaonica"),
        _item("Igraonica i rodjendaonica Magic - Bazar"),
        _item('PS5 Igraonica "Crash"'),
    ]


def hotel_items() -> list[dict[str, Any]]:
    hotel = _item("Cosmoplay igraonica i rodjendaonica")
    hotel.update(
        placeId="ChIJDunavFixture0000001", cid="2000000000000000001", dataId="0x0:0x2",
        title="Hotel Dunavski Cvet", categories=["Хотел"], primaryType="hotel",
        primaryTypeDisplayName="Хотел", googleMapsTypeLabel="Хотел", placeTypes=["hotel", "lodging"],
        businessType="hotel", website=f"{DUNAV}/", websiteDomain="hoteldunavskicvet.rs",
        phone="021 5550001", phoneIntl="+381 21 5550001", phone2=None, phoneIntl2=None, emails=[],
        latitude=45.2581, longitude=19.8590, matchedQuery="хотел", rank=1,
        googleMapsUri="https://maps.google.com/?cid=2000000000000000001",
    )  # fmt: skip
    return [hotel]


def ig_items() -> list[dict[str, Any]]:
    t2p = copy.deepcopy(next(i for i in IG_ITEMS if i["username"] == "time2play.igraonica"))
    post = copy.deepcopy(t2p["latestPosts"][0])
    post.update(
        id="4032598442395398999", shortCode="T2pRadionica1", url=IG_POST, caption=IG_CAPTION,
        timestamp="2026-11-21T10:00:00.000Z", alt="Photo by Time To Play on November 21, 2026.",
    )  # fmt: skip
    t2p["biography"] = IG_BIO
    t2p["latestPosts"] = [post, *t2p["latestPosts"][:2]]
    return [t2p]


def run_json(run_id: str, dataset_id: str, usage: float) -> dict[str, Any]:
    data = copy.deepcopy(KAIX_RUN)
    data["data"].update(id=run_id, defaultDatasetId=dataset_id, usageTotalUsd=usage)
    return data


# --------------------------------------------------------------------------------------- LLM mock


T2P_YES = {
    "evidence": [{"source_url": IG_POST, "quote_orig": "radionica pravljenja maski za decu od 4 do 10 godina",
                  "quote_en": "a mask-making workshop for children aged 4 to 10", "event_date": None}],
    "audience": ["children"], "event_types": ["workshop"], "last_event_date": None,
    "rationale": "Runs kids' workshops (Instagram).", "verdict": "yes", "confidence": 0.86,
}  # fmt: skip


def _reply(content: str, cost: float) -> httpx.Response:
    return httpx.Response(200, json={
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 2000, "completion_tokens": 250, "cost": cost},
    })  # fmt: skip


class LLM:
    """OpenRouter stand-in: answers by JSON-schema name and by which org the prompt is about."""

    def __init__(self, cost: float = 0.0005) -> None:
        self.cost = cost
        self.calls: list[tuple[str, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        name = body["response_format"]["json_schema"]["name"]
        last = "\n".join(str(m["content"]) for m in body["messages"])
        org = "t2p" if "Time 2 Play" in last else "dunav" if "Hotel Dunavski Cvet" in last else "zeka"
        self.calls.append((name, org))
        if name == "people":
            if org == "t2p":
                url = re.search(r"https://www\.instagram\.com/time2play\.igraonica/?", last)
                person = {
                    "full_name": "Jelena Kovač", "role_raw": "Vlasnica", "email": None,
                    "source_url": url.group(0) if url else "", "quote": "Vlasnica: Jelena Kovač",
                }  # fmt: skip
                people = {"people": [person]}
                return _reply(json.dumps(people, ensure_ascii=False), self.cost)
            return _reply((FIX / "people" / "zeka_people.json").read_text(encoding="utf-8"), self.cost)
        if org == "t2p":
            return _reply(json.dumps(T2P_YES, ensure_ascii=False), self.cost)
        fixture = "dunav_no.json" if org == "dunav" else "zeka_yes.json"
        return _reply((FIX / "qualify" / fixture).read_text(encoding="utf-8"), self.cost)


class Mocks:
    def __init__(self, router: respx.MockRouter, llm: LLM) -> None:
        self.llm = llm
        self.kaix_bodies: list[dict[str, Any]] = []
        self.ig_bodies: list[dict[str, Any]] = []
        self.kaix = router.post(f"{API}/acts/kaix~google-maps-places-scraper/runs").mock(
            side_effect=self._kaix
        )
        router.get(f"{API}/actor-runs/kaixRunPlay").respond(
            200, json=run_json("kaixRunPlay", "kaixDsPlay", 0.0003)
        )
        router.get(f"{API}/actor-runs/kaixRunHotel").respond(
            200, json=run_json("kaixRunHotel", "kaixDsHotel", 0.0003)
        )
        router.get(f"{API}/datasets/kaixDsPlay/items").respond(200, json=play_items())
        router.get(f"{API}/datasets/kaixDsHotel/items").respond(200, json=hotel_items())
        self.ig = router.post(f"{API}/acts/apify~instagram-profile-scraper/runs").mock(side_effect=self._ig)
        router.get(f"{API}/actor-runs/igRunFixture01").respond(200, json=IG_RUN)
        router.get(f"{API}/datasets/igDatasetFixture01/items").respond(200, json=ig_items())
        self.openrouter = router.post(OPENROUTER).mock(side_effect=llm)
        z = FIX / "crawl" / "zeka"
        router.get(f"{ZEKA}/robots.txt").respond(200, text=(z / "robots.txt").read_text())
        router.get(f"{ZEKA}/").respond(200, html=(z / "home.html").read_text())
        router.get(f"{ZEKA}/sitemap.xml").respond(
            200, text=(z / "sitemap.xml").read_text(), headers={"content-type": "application/xml"}
        )
        for page in ("radionice", "kontakt", "o-nama"):
            router.get(f"{ZEKA}/{page}").respond(200, html=(z / f"{page}.html").read_text())
        d = FIX / "crawl" / "dunav"
        router.get(f"{DUNAV}/robots.txt").respond(200, text=(d / "robots.txt").read_text())
        router.get(f"{DUNAV}/").respond(
            200, content=(d / "home.html").read_bytes(), headers={"content-type": "text/html"}
        )
        self.t2p_home = router.get(f"{T2P}/").respond(503, text="Service Unavailable")
        self.web_other = router.route().respond(404, html="<h1>404</h1>")  # everything else

    def _kaix(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.kaix_bodies.append(body)
        hotel = any("хотел" in t or "hotel" in t.lower() for t in body["searchTerms"])
        run = (
            run_json("kaixRunHotel", "kaixDsHotel", 0.0003)
            if hotel
            else run_json("kaixRunPlay", "kaixDsPlay", 0.0003)
        )
        return httpx.Response(201, json=run)

    def _ig(self, request: httpx.Request) -> httpx.Response:
        self.ig_bodies.append(json.loads(request.content))
        return httpx.Response(201, json=IG_RUN)

    def paid_calls(self) -> tuple[int, int, int]:
        return self.kaix.call_count, self.ig.call_count, self.openrouter.call_count


@pytest.fixture
def mocks() -> Iterator[Mocks]:
    with respx.mock(assert_all_called=False) as router:
        yield Mocks(router, LLM())


# --------------------------------------------------------------------------------------- DB + gateway


async def _no_sleep(_: float) -> None:
    return None


async def fake_mx(domain: str) -> MxInfo:
    return MxInfo(domain, (f"mx.{domain}",), "other")


@pytest.fixture
def db_url(pg_fresh_db: Any) -> str:
    return pg_fresh_db(migrated=True)


@pytest.fixture
async def pool(db_url: str) -> AsyncIterator[AsyncConnectionPool[Any]]:
    p: AsyncConnectionPool[Any] = AsyncConnectionPool(db_url, min_size=1, max_size=6, open=False)
    await p.open()
    try:
        yield p
    finally:
        await p.close()


def make_gateway(client: httpx.AsyncClient, pool: AsyncConnectionPool[Any]) -> Gateway:
    apify = ApifyActorAdapter(client, "apify-test-token", sleep=_no_sleep)
    adapters = [
        KaixMapsAdapter(apify),
        InstagramProfileAdapter(apify),
        OpenRouterAdapter(client, "openrouter-test-key"),
    ]
    return Gateway(
        RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/compile"}),
        {a.name: a for a in adapters},
        PostgresLedger(pool),
        cache={Capability.LLM: PostgresCache(pool, "llm_cache")},
        sleep=_no_sleep,
    )


@pytest.fixture
async def gateway(pool: AsyncConnectionPool[Any]) -> AsyncIterator[Gateway]:
    async with httpx.AsyncClient() as client:
        yield make_gateway(client, pool)


def config(**kw: Any) -> RunConfig:
    return RunConfig(today=TODAY, mx_lookup=fake_mx, **kw)


async def new_campaign(pool: AsyncConnectionPool[Any], **kw: Any) -> UUID:
    args: dict[str, Any] = {
        "name": "RS igraonice + hoteli, Novi Sad", "country": "RS", "icp_keys": ["play_centre", "hotel"],
        "condition_text": CONDITION, "lead_target": 50, "budget_usd": 1.0, "areas": ["Novi Sad"],
        "max_places": 10, "personas": PERSONAS, **kw,
    }  # fmt: skip
    async with pool.connection() as conn:
        return await repo.create_campaign(conn, **args)


async def rows(pool: AsyncConnectionPool[Any], query: str, params: Any = None) -> list[tuple[Any, ...]]:
    async with pool.connection() as conn:
        cur = await conn.execute(query, params)
        return await cur.fetchall()


async def org_statuses(pool: AsyncConnectionPool[Any], cid: UUID) -> dict[str, str]:
    found = await rows(
        pool,
        "select o.name_orig, co.status from campaign_org co join org o on o.id = co.org_id "
        "where co.campaign_id = %s",
        (cid,),
    )
    return dict(found)  # type: ignore[arg-type]


FINAL_STATUSES = {
    "Igraonica Zeka": "lead_ready",
    "Time 2 Play Igraonica i Rođendaonica": "lead_ready",
    "Hotel Dunavski Cvet": "rejected",
    "Igraonica i rodjendaonica Magic - Bazar": "parked",
    'PS5 Igraonica "Crash"': "parked",
}


# --------------------------------------------------------------------------------------- tests


async def test_run_campaign_end_to_end_offline(pool, gateway, mocks: Mocks, tmp_path: Path) -> None:
    cid = await new_campaign(pool)
    report = await run_campaign(cid, db=pool, gateway=gateway, config=config())

    assert report.stop_reason == "exhausted" and report.status_after == "exhausted", report.as_dict()
    assert report.status_before == "draft" and report.compiled and report.spec_version == 1
    assert report.error is None

    # S0: spec persisted with the country-pack Maps terms and the persona map
    [(icp_mapping, persona_map, feas)] = await rows(
        pool, "select icp_mapping, persona_map, feasibility from campaign_spec where campaign_id = %s", (cid,)
    )
    assert icp_mapping["play_centre"]["maps_terms"][:3] == ["играоница", "рођендаоница", "igraonica"]
    assert {"owner", "manager", "sales", "program_events"} <= set(persona_map)
    # S1: one kaix run per area x ICP, recorded as done on the spec, universe sized
    assert mocks.kaix.call_count == 2
    assert [(b["city"], b["country"], b["maxResults"]) for b in mocks.kaix_bodies] == [
        ("Novi Sad", "RS", 10)
    ] * 2
    runs = feas["discovery"]["runs_done"]
    assert set(runs) == {"novi_sad:play_centre", "novi_sad:hotel"}
    assert {r["status"] for r in runs.values()} == {"ok"} and runs["novi_sad:play_centre"]["places"] == 4
    assert feas["universe_size"] == 5 and feas["with_website_share"] == pytest.approx(
        0.6
    )  # FB-only "site" is no site

    # S4..S11: every org ends in its final status
    assert await org_statuses(pool, cid) == FINAL_STATUSES
    assert report.released == 5 and report.rounds >= 2

    # S6/S7 verdicts: only verified quotes are stored; Time 2 Play qualified on its Instagram post
    verdicts = dict(
        await rows(
            pool,
            "select o.name_orig, v.verdict from campaign_org co join org o on o.id = co.org_id "
            "join verdict v on v.id = co.verdict_id where co.campaign_id = %s",
            (cid,),
        )
    )
    assert verdicts == {
        "Igraonica Zeka": "yes", "Time 2 Play Igraonica i Rođendaonica": "yes", "Hotel Dunavski Cvet": "no",
        "Igraonica i rodjendaonica Magic - Bazar": "no_signal", 'PS5 Igraonica "Crash"': "no_signal",
    }  # fmt: skip
    evidence = await rows(
        pool,
        """
        select o.name_orig, e.channel, e.verified, e.url from campaign_org co
        join org o on o.id = co.org_id join evidence e on e.verdict_id = co.verdict_id
        where co.campaign_id = %s
          and o.name_orig in ('Igraonica Zeka', 'Time 2 Play Igraonica i Rođendaonica')
        order by o.name_orig, e.rank
        """,
        (cid,),
    )
    assert all(v for _, _, v, _ in evidence)
    zeka_ev = [e for e in evidence if e[0] == "Igraonica Zeka"]
    t2p_ev = [e for e in evidence if e[0] != "Igraonica Zeka"]
    assert len(zeka_ev) == 3 and {c for _, c, _, _ in zeka_ev} == {"web", "event"}
    assert [(c, u) for _, c, _, u in t2p_ev] == [("ig", IG_POST)]

    # S8: one Instagram run, for the only org with an IG handle and no website verdict
    assert mocks.ig.call_count == 1 and mocks.ig_bodies == [{"usernames": ["time2play.igraonica"]}]
    assert report.social["accepted"] == 1 and report.social["posts_stored"] == 3

    # S9 people + persona matching
    persons = await rows(
        pool,
        "select o.name_orig, p.full_name, p.persona_key, p.role_tier, p.source_type from person p "
        "join org o on o.id = p.org_id order by 1, 2",
    )
    assert persons == [
        ("Igraonica Zeka", "Ana Petrović", "playroom_manager", "T2", "org_site"),
        ("Igraonica Zeka", "Milica Jovanović", "owner", "T1", "org_site"),
        ("Igraonica Zeka", "Stefan Ilić", None, None, "org_site"),
        ("Time 2 Play Igraonica i Rođendaonica", "Jelena Kovač", "owner", "T1", "org_social"),
    ]

    # S10 contacts: classified + tiered (no paid verifier: org-published emails stay tier C)
    contacts = await rows(
        pool,
        """
        select o.name_orig, cp.channel, cp.value, cp.email_class, cp.tier, cp.verify_status
        from contact_point cp join org o on o.id = cp.org_id
        where cp.channel = 'email' order by 1, 3
        """,
    )
    assert contacts == [
        ("Igraonica Zeka", "email", "info@igraonica-zeka.rs", "role", "C", "unknown"),
        ("Igraonica Zeka", "email", "milica.jovanovic@igraonica-zeka.rs", "personal_work", "C", "unknown"),
        ("Time 2 Play Igraonica i Rođendaonica", "email", "kontakt.6@gmail.com", "org_freemail", "C",
         "freemail_published"),
    ]  # fmt: skip

    # S11 leads: up to 2 per org, T1 first; lead_unit org -> one counted lead per org
    leads = await rows(
        pool,
        """
        select o.name_orig, p.full_name, l.tier, l.persona_key, l.counted, l.status from lead l
        join org o on o.id = l.org_id left join person p on p.id = l.person_id
        where l.campaign_id = %s order by 1, l.score desc
        """,
        (cid,),
    )
    assert leads == [
        ("Igraonica Zeka", "Milica Jovanović", "C", "owner", True, "ready"),
        ("Igraonica Zeka", "Ana Petrović", "C", "playroom_manager", False, "ready"),
        ("Time 2 Play Igraonica i Rođendaonica", "Jelena Kovač", "C", "owner", True, "ready"),
    ]
    snap = report.snapshot
    assert snap["leads_counted"] == 2 and snap["leads_total"] == 3 and snap["leads_by_tier"]["C"] == 3
    assert snap["persons"] == 4 and snap["verdicts"] == {"yes": 2, "no": 1, "no_signal": 2}

    # ledger: every paid call is a provider_call row of the campaign; spend matches the snapshot
    ledger = await rows(
        pool,
        "select stage, capability, purpose, status, coalesce(actual_usd, est_usd)::float8 from provider_call "
        "where campaign_id = %s order by ts",
        (cid,),
    )
    by_stage: dict[tuple[str, str, str], int] = {}
    for stage, cap, purpose, status, _ in ledger:
        assert status == "ok"
        by_stage[(stage, cap, purpose)] = by_stage.get((stage, cap, purpose), 0) + 1
    assert by_stage == {
        ("S1", "discovery", "maps"): 2,
        ("qualify", "llm", "qualify"): 3,  # Zeka, Dunav, Time 2 Play (after Instagram)
        ("S8", "social_profile", "instagram"): 1,
        ("people", "llm", "extract_people"): 2,
    }
    spend = sum(r[4] for r in ledger)
    assert snap["spend_usd"] == pytest.approx(spend) and 0 < spend < 0.05
    assert snap["spend_by_stage"]["S1"] == pytest.approx(2 * 0.0003 + 5 * 0.00008, abs=1e-6)
    assert report.cost_usd == pytest.approx(spend, abs=1e-6)
    assert mocks.openrouter.call_count == 5 and sorted(mocks.llm.calls) == [
        ("people", "t2p"), ("people", "zeka"), ("qualify_verdict", "dunav"), ("qualify_verdict", "t2p"),
        ("qualify_verdict", "zeka"),
    ]  # fmt: skip

    # CSV export
    out = tmp_path / "leads.csv"
    text = await export_leads_csv(cid, pool, path=out)
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")
    table = list(csv.DictReader(io.StringIO(text)))
    assert list(table[0]) == list(EXPORT_COLUMNS) and len(table) == 3
    by_person = {r["person"]: r for r in table}
    milica, jelena = by_person["Milica Jovanović"], by_person["Jelena Kovač"]
    assert milica["email"] == "milica.jovanovic@igraonica-zeka.rs" and milica["tier"] == "C"
    assert milica["verdict"] == "yes" and milica["evidence_url"] == f"{ZEKA}/radionice"
    assert jelena["email"] == "kontakt.6@gmail.com" and jelena["email_class"] == "org_freemail"
    assert (
        jelena["top_quote_orig"] == T2P_YES["evidence"][0]["quote_orig"] and jelena["evidence_url"] == IG_POST
    )
    assert jelena["instagram"].startswith("https://www.instagram.com/time2play.igraonica")

    # resume: a second run finds nothing to do and makes no paid call
    paid = mocks.paid_calls()
    [(n_ledger,)] = await rows(pool, "select count(*) from provider_call where campaign_id = %s", (cid,))
    again = await run_campaign(cid, db=pool, gateway=gateway, config=config())
    assert again.stop_reason == "exhausted" and not again.compiled and again.released == 0
    assert [d["status"] for d in again.discovery] == ["done_before", "done_before"]
    assert mocks.paid_calls() == paid
    assert (await rows(pool, "select count(*) from provider_call where campaign_id = %s", (cid,)))[0][
        0
    ] == n_ledger
    assert await org_statuses(pool, cid) == FINAL_STATUSES
    assert again.snapshot["leads_counted"] == 2 and again.snapshot["leads_total"] == 3


async def test_target_reached_stops_releasing(pool, gateway, mocks: Mocks) -> None:
    cid = await new_campaign(pool, lead_target=1)
    report = await run_campaign(cid, db=pool, gateway=gateway, config=config(batch_size=2))
    assert report.stop_reason == "target_reached" and report.status_after == "done"
    assert report.snapshot["leads_counted"] >= 1
    # released in batches of 2 by priority: the target was met before the whole universe was released
    statuses = await org_statuses(pool, cid)
    assert list(statuses.values()).count("candidate") >= 1
    assert report.released < 5


async def test_budget_stop_then_resume_after_raising_the_budget(pool, gateway, mocks: Mocks) -> None:
    mocks.llm.cost = 0.02  # every LLM call is expensive: the second one cannot fit
    cid = await new_campaign(pool, budget_usd=0.012, levers={"discovery_budget_usd": 0.005})
    first = await run_campaign(
        cid, db=pool, gateway=gateway, config=config(concurrency={"qualify": 1, "people": 1})
    )
    assert first.stop_reason == "budget" and first.status_after == "budget_blocked"
    assert mocks.kaix.call_count == 2 and mocks.openrouter.call_count == 1
    snap = first.snapshot
    assert snap["spend_usd"] > snap["budget_usd"] - 0.001  # spent up to the cap (the estimate fit)
    blocked = await rows(
        pool,
        "select status, last_error_class from campaign_org where campaign_id = %s and last_error_class = "
        "'BudgetExceeded'",
        (cid,),
    )
    assert blocked and {s for s, _ in blocked} <= {"prefiltered", "qualified", "email_pending"}
    [(n_blocked_rows,)] = await rows(
        pool,
        "select count(*) from provider_call where campaign_id = %s and status = 'budget_blocked'",
        (cid,),
    )
    assert n_blocked_rows >= 1

    # the campaign cannot start again until the budget is raised
    again = await run_campaign(cid, db=pool, gateway=gateway, config=config())
    assert again.stop_reason == "budget" and mocks.openrouter.call_count == 1

    async with pool.connection() as conn:
        await conn.execute("update campaign set budget_usd = 5 where id = %s", (cid,))
    resumed = await run_campaign(cid, db=pool, gateway=gateway, config=config())
    assert resumed.stop_reason == "exhausted" and resumed.status_after == "exhausted"
    assert mocks.kaix.call_count == 2  # discovery is not repeated
    assert await org_statuses(pool, cid) == FINAL_STATUSES
    assert resumed.snapshot["leads_counted"] == 2


async def test_stage_subset_and_limit(pool, gateway, mocks: Mocks) -> None:
    cid = await new_campaign(pool)
    first = await run_campaign(
        cid, db=pool, gateway=gateway, config=config(stages=["compile", "discover", "release"], limit=2)
    )
    assert first.stop_reason == "single_pass" and first.status_after == "draft"  # subsets leave status alone
    assert first.released == 2
    statuses = await org_statuses(pool, cid)
    assert sorted(statuses.values()) == ["candidate"] * 3 + ["released"] * 2
    crawl = await run_campaign(cid, db=pool, gateway=gateway, config=config(stages=["crawl"]))
    assert crawl.stages["crawl"].claimed == 2 and mocks.openrouter.call_count == 0
    # a full run with --limit 1 releases one more org and pauses
    limited = await run_campaign(cid, db=pool, gateway=gateway, config=config(limit=1))
    assert limited.stop_reason == "limit" and limited.status_after == "paused" and limited.released == 1
    assert list((await org_statuses(pool, cid)).values()).count("candidate") == 2


async def test_one_runner_per_campaign(pool, gateway, mocks: Mocks, db_url: str) -> None:
    cid = await new_campaign(pool)
    async with await psycopg.AsyncConnection.connect(db_url, autocommit=True) as holder:
        assert await repo.try_lock(holder, cid)
        report = await run_campaign(cid, db=pool, gateway=gateway, config=config())
        assert report.stop_reason == "already_running" and mocks.kaix.call_count == 0
        await repo.unlock(holder, cid)


async def test_console_pause_is_honoured(pool, gateway, mocks: Mocks) -> None:
    cid = await new_campaign(pool)
    paused: list[str] = []

    def pause_after_discovery(event: str, data: Any) -> None:
        if event == "discovered" and not paused:
            paused.append(event)
            with psycopg.connect(pool.conninfo, autocommit=True) as conn:
                conn.execute("update campaign set status = 'paused' where id = %s", (cid,))

    report = await run_campaign(
        cid, db=pool, gateway=gateway, config=config(on_progress=pause_after_discovery)
    )
    assert report.stop_reason == "paused" and report.status_after == "paused"
    assert mocks.kaix.call_count == 1  # stopped before the second sweep
    assert report.released == 0


# --------------------------------------------------------------------------------------- command worker


async def test_command_worker_runs_the_campaign(pool, mocks: Mocks, db_url: str) -> None:
    from bizhack.campaign import commands as campaign_commands

    @asynccontextmanager
    async def runtime() -> AsyncIterator[Runtime]:
        async with httpx.AsyncClient() as client:
            yield Runtime(url=db_url, pool=pool, gateway=make_gateway(client, pool), settings=Settings(),
                          client=client)  # fmt: skip

    def hook(cfg: RunConfig) -> RunConfig:
        cfg.today, cfg.mx_lookup = TODAY, fake_mx
        return cfg

    cid = await new_campaign(pool, status="approved")
    async with pool.connection() as conn:
        compile_id = await enqueue(conn, "campaign.compile", campaign_id=cid, payload={"max_places": 10})
        start_id = await enqueue(conn, "campaign.start", campaign_id=cid, payload={"batch_size": 10})
    command_handlers.reset_registry()
    campaign_commands.set_runtime_factory(runtime, hook)
    campaign_commands.register()
    try:
        stats = await CommandWorker(db_url, retry_backoff_s=0).run_once()
    finally:
        campaign_commands.set_runtime_factory(None)
        command_handlers.reset_registry()
    assert stats.done == 2 and stats.failed == 0
    results = dict(
        await rows(pool, "select id, result from command where id = any(%s)", ([compile_id, start_id],))
    )
    assert (
        results[compile_id]["spec_version"] == 1
        and "играоница" in results[compile_id]["maps_terms"]["play_centre"]
    )
    start = results[start_id]
    assert start["runner"] == "background" and start["runner_outcome"]["ok"] is True
    outcome = start["runner_outcome"]["result"]
    assert outcome["stop_reason"] == "exhausted" and outcome["leads_counted"] == 2
    [(status,)] = await rows(pool, "select status from campaign where id = %s", (cid,))
    assert status == "exhausted"
    assert await org_statuses(pool, cid) == FINAL_STATUSES


# --------------------------------------------------------------------------------------- CLI


@pytest.fixture(autouse=True)
def _reset_structlog() -> Iterator[None]:
    yield
    structlog.reset_defaults()  # `campaign run` configures logging process-wide


def test_cli_create_run_status_export(db_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The CLI wiring against a real database. No provider keys in tests (conftest), so the runtime
    gateway has no adapters: the run makes no network call and finds no places."""
    from bizhack.cli import app

    monkeypatch.setenv("DATABASE_URL", db_url)
    cli = CliRunner()
    res = cli.invoke(app, [
        "campaign", "create", "--country", "RS", "--icp", "play_centre", "--icp", "hotel",
        "--area", "Novi Sad", "--condition", CONDITION, "--target", "50", "--budget", "3",
        "--max-places", "150", "--linkedin", "off",
    ])  # fmt: skip
    assert res.exit_code == 0, res.output
    cid = re.search(r"campaign ([0-9a-f-]{36})", res.output).group(1)  # type: ignore[union-attr]
    assert "maps terms ['играоница'" in res.output and f"bizhack campaign run {cid[:8]}" in res.output
    with psycopg.connect(db_url) as conn:
        row = conn.execute(
            "select country, icp_keys, areas, max_places, lead_target, budget_usd, linkedin_mode, personas, "
            "status, current_spec_version from campaign where id = %s",
            (cid,),
        ).fetchone()
    assert row is not None
    assert row[:7] == ("RS", ["play_centre", "hotel"], ["Novi Sad"], 150, 50, 3, "off")
    assert row[7] == PERSONAS and row[8:] == ("draft", 1)

    res = cli.invoke(app, ["campaign", "run", cid[:8], "--json", "-q"])
    assert res.exit_code == 0, res.output
    report = json.loads(res.stdout)
    assert report["stop_reason"] == "exhausted" and report["status_after"] == "exhausted"
    assert {d["status"] for d in report["discovery"]} == {"error"}  # no Apify adapter without a token

    with psycopg.connect(db_url) as conn:  # pretend a lead exists so status/export have content
        org = conn.execute(
            "insert into org (country, icp_class, icp_types, name_orig, script, name_latn) "
            "values ('RS', 'private', '{play_centre}', 'Igraonica Test', 'Latn', 'Igraonica Test') "
            "returning id"
        ).fetchone()[0]  # type: ignore[index]
        conn.execute(
            "insert into campaign_org (campaign_id, org_id, status) values (%s, %s, 'lead_ready')", (cid, org)
        )
        cp = conn.execute(
            "insert into contact_point (org_id, channel, value, value_norm, provenance, tier) "
            "values (%s, 'phone', '+381211234567', '+381211234567', 'vendor:maps', 'D') returning id",
            (org,),
        ).fetchone()[0]  # type: ignore[index]
        conn.execute(
            "insert into lead (campaign_id, org_id, best_contact_id, tier, counted) "
            "values (%s, %s, %s, 'D', true)",
            (cid, org, cp),
        )
    res = cli.invoke(app, ["campaign", "status", cid[:8]])
    assert res.exit_code == 0, res.output
    assert "[exhausted]" in res.output and "leads: 1/50 counted (org)" in res.output and "D 1" in res.output
    assert "S1 novi_sad:play_centre: error" in res.output
    res = cli.invoke(app, ["campaign", "status", cid, "--json"])
    assert json.loads(res.stdout)["funnel"]["lead_ready"] == 1

    out = tmp_path / "out.csv"
    res = cli.invoke(app, ["campaign", "export", cid[:8], "--out", str(out)])
    assert res.exit_code == 0 and "wrote 1 lead(s)" in res.output
    assert "Igraonica Test" in out.read_text(encoding="utf-8-sig")

    res = cli.invoke(app, ["campaign", "list"])
    assert res.exit_code == 0 and cid[:8] in res.output
    res = cli.invoke(app, ["campaign", "status", "zzzzzzzz"])
    assert res.exit_code == 1 and "no campaign id starts with" in res.output


def test_cli_create_rejects_unknown_keys(db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from bizhack.cli import app

    monkeypatch.setenv("DATABASE_URL", db_url)
    res = CliRunner().invoke(app, ["campaign", "create", "--country", "RS", "--icp", "igraonica",
                                   "--target", "5", "--budget", "1"])  # fmt: skip
    assert res.exit_code == 1 and "unknown ICP key" in res.output
    res = CliRunner().invoke(app, ["campaign", "create", "--country", "XX", "--icp", "hotel",
                                   "--target", "5", "--budget", "1"])  # fmt: skip
    assert res.exit_code == 1 and "unknown country" in res.output
