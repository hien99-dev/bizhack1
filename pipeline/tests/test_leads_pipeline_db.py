"""S5 -> S11 end to end on a throwaway PostGIS container (db/migrations applied in order).

Websites and OpenRouter are mocked with respx, MX with a fake resolver: no network, no keys.
Needs Docker; skips cleanly without it.
"""

from __future__ import annotations

import csv
import io
import json
import shutil
import subprocess
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
import respx
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from bizhack.contacts import process_contacts
from bizhack.crawl import process_crawl
from bizhack.email.mx import MxInfo
from bizhack.gateway import Gateway, PostgresCache, PostgresLedger, RouteTable
from bizhack.gateway.adapters.openrouter import OpenRouterAdapter
from bizhack.leads import EXPORT_COLUMNS, export_leads_csv, process_leads, run_chain
from bizhack.people import process_people
from bizhack.qualify import SOCIAL_RECHECK_STATUSES, process_qualify

pytestmark = pytest.mark.db

MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
FIX = Path(__file__).parent / "fixtures"
IMAGE = "postgis/postgis:16-3.4"
PASSWORD = "bizhack-test"
TODAY = date(2026, 11, 26)
ZEKA = "https://igraonica-zeka.rs"
DUNAV = "https://hoteldunavskicvet.rs"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"


def _docker(*args: str, stdin: str | None = None, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], input=stdin, capture_output=True, text=True, timeout=timeout, check=False
    )


@pytest.fixture(scope="module")
def pg_url() -> Iterator[str]:
    if shutil.which("docker") is None or _docker("info", timeout=30).returncode != 0:
        pytest.skip("docker is not available")
    if _docker("image", "inspect", IMAGE).returncode != 0:
        pytest.skip(f"{IMAGE} is not pulled")
    name = f"bizhack-test-stages-{uuid.uuid4().hex[:8]}"
    run = _docker("run", "-d", "--rm", "--name", name, "-e", f"POSTGRES_PASSWORD={PASSWORD}",
                  "-p", "127.0.0.1::5432", IMAGE)  # fmt: skip
    if run.returncode != 0:
        pytest.skip(f"cannot start {IMAGE}: {run.stderr.strip()}")
    try:
        port = _docker("port", name, "5432/tcp").stdout.split()[0].rsplit(":", 1)[1]
        base = f"postgresql://postgres:{PASSWORD}@127.0.0.1:{port}"
        deadline = time.monotonic() + 120
        while True:
            try:
                with psycopg.connect(f"{base}/postgres", connect_timeout=2, autocommit=True) as admin:
                    admin.execute("create database stages template template0")
                break
            except psycopg.OperationalError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)
        for path in sorted(MIGRATIONS.glob("*.sql")):
            psql = ["psql", "-U", "postgres", "-d", "stages", "-v", "ON_ERROR_STOP=1", "-q", "-1", "-f", "-"]
            res = _docker("exec", "-i", name, *psql, stdin=path.read_text(encoding="utf-8"), timeout=180)
            if res.returncode != 0:
                raise RuntimeError(f"migration {path.name} failed:\n{res.stderr}")
        yield f"{base}/stages"
    finally:
        _docker("rm", "-f", name, timeout=60)


@pytest.fixture
async def pool(pg_url: str) -> AsyncIterator[AsyncConnectionPool[Any]]:
    p: AsyncConnectionPool[Any] = AsyncConnectionPool(pg_url, min_size=1, max_size=4, open=False)
    await p.open()
    try:
        yield p
    finally:
        await p.close()


async def _no_sleep(_: float) -> None:
    return None


async def fake_mx(domain: str) -> MxInfo:
    return MxInfo(domain, (f"mx.{domain}",), "other")


IG_POST = "https://www.instagram.com/p/ZvEzD1/"
IG_CAPTION = "Ove subote radionica pravljenja maski za decu od 4 do 10 godina! Prijave u DM."
IG_BIO = "Kids Club Zvezdica – igraonica i dečji rođendani, Novi Sad. Vlasnica: Jelena Kovač"
ZVEZDICA_YES = {
    "evidence": [{"source_url": IG_POST, "quote_orig": "radionica pravljenja maski za decu od 4 do 10 godina",
                  "quote_en": "a mask-making workshop for children aged 4 to 10", "event_date": None}],
    "audience": ["children"], "event_types": ["workshop"], "last_event_date": None,
    "rationale": "Runs kids' workshops (Instagram).", "verdict": "yes", "confidence": 0.86,
}  # fmt: skip
ZVEZDICA_PEOPLE = {
    "people": [{"full_name": "Jelena Kovač", "role_raw": "Vlasnica", "email": None,
                "source_url": "https://www.instagram.com/zvezdica/", "quote": "Vlasnica: Jelena Kovač"}]
}  # fmt: skip


def _reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 2000, "completion_tokens": 250, "cost": 0.0005},
    })  # fmt: skip


def _llm_reply(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    name = body["response_format"]["json_schema"]["name"]
    last = body["messages"][-1]["content"]
    if "Zvezdica" in last:
        return _reply(json.dumps(ZVEZDICA_PEOPLE if name == "people" else ZVEZDICA_YES, ensure_ascii=False))
    if name == "people":
        fixture = FIX / "people" / "zeka_people.json"
    elif "Hotel Dunavski Cvet" in last:
        fixture = FIX / "qualify" / "dunav_no.json"
    else:
        fixture = FIX / "qualify" / "zeka_yes.json"
    return _reply(fixture.read_text())


def mock_web(router: respx.MockRouter) -> respx.Route:
    z = FIX / "crawl" / "zeka"
    router.get(f"{ZEKA}/robots.txt").respond(200, text=(z / "robots.txt").read_text())
    router.get(f"{ZEKA}/").respond(200, html=(z / "home.html").read_text())
    router.get(f"{ZEKA}/sitemap.xml").respond(200, text=(z / "sitemap.xml").read_text(),
                                              headers={"content-type": "application/xml"})  # fmt: skip
    for page in ("radionice", "kontakt", "o-nama"):
        router.get(f"{ZEKA}/{page}").respond(200, html=(z / f"{page}.html").read_text())
    d = FIX / "crawl" / "dunav"
    router.get(f"{DUNAV}/robots.txt").respond(200, text=(d / "robots.txt").read_text())
    router.get(f"{DUNAV}/").respond(
        200, content=(d / "home.html").read_bytes(), headers={"content-type": "text/html"}
    )
    router.get(url__regex=r"https://(igraonica-zeka|hoteldunavskicvet)\.rs/.*").respond(
        404, html="<h1>404</h1>"
    )
    return router.post(OPENROUTER).mock(side_effect=_llm_reply)


async def seed(
    pool: AsyncConnectionPool[Any], *, budget: float = 5.0, name: str = "RS igraonice pilot"
) -> dict[str, Any]:
    async with pool.connection() as conn:

        async def org(
            name_orig: str, website: str | None, site: str | None, icp: str, phones: list[str]
        ) -> Any:
            cur = await conn.execute(
                """
                insert into org (country, icp_class, icp_types, name_orig, script, name_latn, city,
                                 website_url, website_domain, site_key, has_own_domain, phones_e164)
                values ('RS', 'private', %s, %s, 'Latn', %s, 'Novi Sad', %s, %s, %s, %s, %s) returning id
                """,
                ([icp], name_orig, name_orig, website, site, site, site is not None, phones),
            )
            return (await cur.fetchone())[0]  # type: ignore[index]

        ids = {
            "zeka": await org(
                "Igraonica Zeka", f"{ZEKA}/", "igraonica-zeka.rs", "play_centre", ["+381214567890"]
            ),
            "dunav": await org("Hotel Dunavski Cvet", f"{DUNAV}/", "hoteldunavskicvet.rs", "hotel", []),
            "balon": await org("Rođendaonica Balon", None, None, "play_centre", []),
            "zvezdica": await org("Kids Club Zvezdica", None, None, "play_centre", []),
        }
        await conn.execute(
            "insert into social_profile (org_id, platform, handle, url, match_method, match_score) "
            "values (%s, 'instagram', %s, %s, 'maps_listing', 0.9)",
            (ids["zvezdica"], f"zvezdica.{ids['zvezdica'].hex[:6]}", "https://www.instagram.com/zvezdica/"),
        )
        cur = await conn.execute(
            """
            insert into campaign (name, country, icp_keys, condition_text, personas, lead_target, budget_usd,
                                  status)
            values (%s, 'RS', '{play_centre,hotel}', 'runs events or activities for kids or families',
                    '["owner", "head", "playroom_manager", "marketing_pr", "program_events"]', 50, %s,
                    'running')
            returning id
            """,
            (name, budget),
        )
        ids["campaign"] = (await cur.fetchone())[0]  # type: ignore[index]
        for i, key in enumerate(("zeka", "dunav", "balon", "zvezdica")):
            await conn.execute(
                "insert into campaign_org (campaign_id, org_id, status, priority) "
                "values (%s, %s, 'released', %s)",
                (ids["campaign"], ids[key], 10 - i),
            )
    return ids


async def rows(pool: AsyncConnectionPool[Any], query: str, params: Any = None) -> list[tuple[Any, ...]]:
    async with pool.connection() as conn:
        cur = await conn.execute(query, params)
        return await cur.fetchall()


async def statuses(pool: AsyncConnectionPool[Any], ids: dict[str, Any]) -> dict[str, str]:
    found = dict(
        await rows(pool, "select org_id, status from campaign_org where campaign_id = %s", (ids["campaign"],))
    )
    return {k: found[v] for k, v in ids.items() if k != "campaign"}


@pytest.fixture
async def gateway(pool: AsyncConnectionPool[Any]) -> AsyncIterator[Gateway]:
    async with httpx.AsyncClient() as client:
        yield Gateway(
            RouteTable.from_yaml(), {"openrouter": OpenRouterAdapter(client, "test-key")},
            PostgresLedger(pool), cache=PostgresCache(pool, "llm_cache"), sleep=_no_sleep,
        )  # fmt: skip


async def test_full_chain_produces_leads_and_csv(pool, gateway, tmp_path: Path) -> None:
    ids = await seed(pool)
    cid = ids["campaign"]
    with respx.mock(assert_all_called=False) as router:
        llm = mock_web(router)

        crawl = await process_crawl(cid, None, gateway, pool)
        assert crawl.claimed == 4 and crawl.statuses == {"fetched": 4}
        assert crawl.errors == {"no_website": 2}
        pages = dict(await rows(pool, "select org_id, count(*) from page group by org_id"))
        assert pages[ids["zeka"]] == 4 and pages[ids["dunav"]] == 1
        [(n_blobs,)] = await rows(pool, "select count(*) from blob where key like 'page-text/%%'")
        assert n_blobs == 5
        ident = await rows(
            pool, "select scheme, value from org_identifier where org_id = %s order by 1", (ids["zeka"],)
        )
        assert ident == [("RS_MB", "21087653"), ("RS_PIB", "108456326")]
        socials = await rows(pool, "select platform, handle from social_profile where org_id = %s order by 1",
                             (ids["zeka"],))  # fmt: skip
        assert socials == [("facebook", "igraonicazekans"), ("instagram", "igraonica.zeka")]
        [(events,)] = await rows(
            pool, "select s.jsonld_events from page p join page_signal s on s.page_id = p.id "
                  "where p.url_canonical = %s", (f"{ZEKA}/radionice",),
        )  # fmt: skip
        assert [e["start_date"] for e in events] == ["2026-11-28", "2026-12-27"]

        qualify = await process_qualify(cid, None, gateway, pool, today=TODAY)
        assert await statuses(pool, ids) == {
            "zeka": "qualified", "dunav": "rejected", "balon": "parked", "zvezdica": "social_pending",
        }  # fmt: skip
        assert llm.call_count == 2 and qualify.cost_usd == pytest.approx(0.001)
        [(campaign_key,)] = await rows(pool, "select condition_key from campaign where id = %s", (cid,))
        assert campaign_key is None  # left alone: S0 uses it as the lexicon key
        [(cond_key, cond_text)] = await rows(
            pool, "select v.condition_key, c.text from verdict v join condition c using (condition_key) "
                  "where v.org_id = %s", (ids["zeka"],),
        )  # fmt: skip
        assert cond_key.startswith("kids_family_events_") and cond_text.startswith("runs events")
        verdicts = dict(await rows(pool, "select org_id, verdict from verdict"))
        assert verdicts[ids["zeka"]] == "yes" and verdicts[ids["balon"]] == "no_signal"
        ev = await rows(
            pool, "select e.channel, e.verified, e.page_id is not null from evidence e "
                  "join verdict v on v.id = e.verdict_id where v.org_id = %s order by e.rank", (ids["zeka"],),
        )  # fmt: skip
        assert len(ev) == 3 and all(v for _, v, _ in ev) and {c for c, _, _ in ev} == {"web", "event"}
        ledger = await rows(
            pool, "select stage, purpose, status from provider_call where campaign_id = %s", (cid,)
        )
        assert sorted(ledger) == [("qualify", "qualify", "ok")] * 2
        [(band, cost)] = await rows(
            pool, "select prefilter_band, cost_usd from campaign_org where campaign_id = %s and org_id = %s",
            (cid, ids["zeka"]),
        )  # fmt: skip
        assert band == "strong" and float(cost) == pytest.approx(0.0005)

        people = await process_people(cid, None, gateway, pool)
        assert people.statuses == {"email_pending": 1} and people.details["people"] == 3
        persons = await rows(pool, "select full_name, persona_key, role_tier from person where org_id = %s "
                                   "order by full_name", (ids["zeka"],))  # fmt: skip
        assert persons == [
            ("Ana Petrović", "playroom_manager", "T2"), ("Milica Jovanović", "owner", "T1"),
            ("Stefan Ilić", None, None),
        ]  # fmt: skip

        contacts = await process_contacts(cid, None, gateway, pool, mx_lookup=fake_mx)
        assert contacts.statuses == {"lead_ready": 1}
        cps = await rows(
            pool, "select cp.channel, cp.value, cp.email_class, p.full_name, cp.tier, cp.verify_status "
                  "from contact_point cp left join person p on p.id = cp.person_id where cp.org_id = %s "
                  "order by cp.channel, cp.value", (ids["zeka"],),
        )  # fmt: skip
        assert cps == [
            ("email", "info@igraonica-zeka.rs", "role", None, "C", "unknown"),
            (
                "email",
                "milica.jovanovic@igraonica-zeka.rs",
                "personal_work",
                "Milica Jovanović",
                "C",
                "unknown",
            ),
            ("phone", "+381214567890", None, None, "C", "not_checked"),
            ("phone", "+381645551234", None, None, "C", "not_checked"),
        ]
        [(mx_hosts,)] = await rows(
            pool, "select mx_hosts from domain_fact where domain = 'igraonica-zeka.rs'"
        )
        assert mx_hosts == ["mx.igraonica-zeka.rs"]

        leads = await process_leads(cid, None, None, pool)
        assert leads.details["lead_tiers"] == {"C": 2}
        lead_rows = await rows(
            pool,
            "select p.full_name, l.tier, l.counted from lead l join person p on p.id = l.person_id "
            "where l.campaign_id = %s order by l.score desc",
            (cid,),
        )
        # lead_unit "org" (default): only the org's best lead counts toward lead_target
        assert lead_rows == [("Milica Jovanović", "C", True), ("Ana Petrović", "C", False)]

        out = tmp_path / "leads.csv"
        text = await export_leads_csv(cid, pool, path=out)
        assert out.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM for Excel
        table = list(csv.DictReader(io.StringIO(text)))
        assert list(table[0]) == list(EXPORT_COLUMNS)
        milica, ana = table
        assert milica["person"] == "Milica Jovanović" and milica["persona"] == "owner"
        assert (
            milica["email"] == "milica.jovanovic@igraonica-zeka.rs"
            and milica["email_class"] == "personal_work"
        )
        assert milica["role"] == "Vlasnica igraonice" and milica["tier"] == "C"
        assert milica["instagram"].startswith("https://www.instagram.com/igraonica.zeka")
        assert (
            milica["phone"] == "+381214567890"
            and milica["verdict"] == "yes"
            and milica["confidence"] == "0.94"
        )
        assert milica["top_quote_orig"].startswith("Сваке суботе") and milica["quote_en"].startswith(
            "Every Saturday"
        )
        assert milica["evidence_url"] == f"{ZEKA}/radionice" and milica["campaign"] == "RS igraonice pilot"
        assert ana["email"] == "info@igraonica-zeka.rs"  # Milica's own address is never Ana's

        # Idempotent re-runs: verdict reuse (no LLM call), crawl cache (no HTTP), same lead rows.
        web_calls = len(router.calls) - llm.call_count
        async with pool.connection() as conn:
            await conn.execute("update campaign_org set status = 'released' "
                               "where campaign_id = %s and org_id = %s",
                               (cid, ids["zeka"]))  # fmt: skip
        await process_crawl(cid, None, gateway, pool)
        assert len(router.calls) - llm.call_count == web_calls
        again = await process_qualify(cid, None, gateway, pool, today=TODAY)
        assert again.details.get("reused") == 1 and llm.call_count == 3  # 3rd call was S9
        before = await rows(pool, "select id from lead where campaign_id = %s order by id", (cid,))
        await process_leads(cid, None, None, pool)
        assert await rows(pool, "select id from lead where campaign_id = %s order by id", (cid,)) == before

        # console org.rerun_stage {"stage": "people"} queues the org as people_pending with attempts 0
        async with pool.connection() as conn:
            await conn.execute(
                "update campaign_org set status = 'people_pending', attempts = 0 "
                "where campaign_id = %s and org_id = %s", (cid, ids["zeka"]),
            )  # fmt: skip
        rerun = await process_people(cid, None, gateway, pool)
        assert rerun.claimed == 1 and rerun.statuses == {"email_pending": 1}
        [(n_people,)] = await rows(pool, "select count(*) from person where org_id = %s", (ids["zeka"],))
        assert n_people == 3  # upserted, not duplicated


async def test_budget_cap_stops_qualification_without_spending(pool, gateway) -> None:
    ids = await seed(pool, budget=0.0, name="zero budget")
    cid = ids["campaign"]
    with respx.mock(assert_all_called=False) as router:
        llm = mock_web(router)
        await process_crawl(cid, [ids["zeka"]], gateway, pool)
        # no LLM cache: an identical bundle from the other test would be a free cache hit
        report = await process_qualify(cid, [ids["zeka"]], gateway, pool, today=TODAY, cache_ttl_s=None)
    assert report.budget_blocked and llm.call_count == 0
    [(status, err)] = await rows(
        pool, "select status, last_error_class from campaign_org where campaign_id = %s and org_id = %s",
        (cid, ids["zeka"]),
    )  # fmt: skip
    assert (status, err) == ("prefiltered", "BudgetExceeded")
    [(blocked,)] = await rows(pool, "select count(*) from provider_call where campaign_id = %s "
                                    "and status = 'budget_blocked'", (cid,))  # fmt: skip
    assert blocked == 1


async def test_run_chain_on_a_second_campaign_reuses_crawl_and_verdicts(pool, gateway) -> None:
    ids = await seed(pool, name="chain")
    with respx.mock(assert_all_called=False) as router:
        llm = mock_web(router)
        reports = await run_chain(
            ids["campaign"], db=pool, gateway=gateway, qualify_opts={"today": TODAY},
            contacts_opts={"mx_lookup": fake_mx},
        )  # fmt: skip
    stages = [r.stage for r in reports]
    assert stages[:6] == ["crawl", "qualify", "people", "contacts", "leads", "crawl"]
    [(n,)] = await rows(pool, "select count(*) from lead where campaign_id = %s", (ids["campaign"],))
    assert n == 2
    assert await statuses(pool, ids) == {
        "zeka": "lead_ready", "dunav": "rejected", "balon": "parked", "zvezdica": "social_pending",
    }  # fmt: skip
    # fresh org ids, so they were crawled; identical bundles may be LLM-cache hits from earlier tests
    assert llm.call_count <= 3


async def test_accepted_instagram_text_requalifies_a_social_pending_org(pool, gateway) -> None:
    ids = await seed(pool, name="social")
    cid, org = ids["campaign"], ids["zvezdica"]
    with respx.mock(assert_all_called=False) as router:
        llm = mock_web(router)
        await process_crawl(cid, None, gateway, pool)
        await process_qualify(cid, None, gateway, pool, today=TODAY)
        assert (await statuses(pool, ids))["zvezdica"] == "social_pending"
        async with pool.connection() as conn:  # what S8 stores for an accepted profile
            cur = await conn.execute(
                "insert into source_record (adapter, adapter_version, source_key, kind, payload, "
                "payload_hash, org_id) values ('apify_instagram', '1', %s, 'social', %s, %s, %s) "
                "returning id",
                (f"instagram:{org}", Jsonb({"biography": IG_BIO, "fullName": "Kids Club Zvezdica"}), org.hex,
                 org),
            )  # fmt: skip
            sr_id = (await cur.fetchone())[0]  # type: ignore[index]
            cur = await conn.execute(
                "update social_profile set fetched_at = now(), match_score = 0.8, "
                "match_method = 'site_link', payload_key = %s where org_id = %s returning id",
                (f"source_record:{sr_id}", org),
            )  # fmt: skip
            profile_id = (await cur.fetchone())[0]  # type: ignore[index]
            await conn.execute(
                "insert into social_post (profile_id, url, posted_at, text_masked) "
                "values (%s, %s, now(), %s)",
                (profile_id, IG_POST, IG_CAPTION),
            )
        calls = llm.call_count
        recheck = await process_qualify(
            cid, None, gateway, pool, today=TODAY, from_statuses=SOCIAL_RECHECK_STATUSES, after_social=True
        )
        assert recheck.claimed == 2  # zvezdica + the parked balon (no social: stays parked)
        assert (await statuses(pool, ids))["zvezdica"] == "qualified"
        assert (await statuses(pool, ids))["balon"] == "parked"
        assert llm.call_count == calls + 1
        ev = await rows(
            pool, "select e.channel, e.url from evidence e join verdict v on v.id = e.verdict_id "
                  "where v.org_id = %s", (org,),
        )  # fmt: skip
        assert ev == [("ig", IG_POST)]
        await process_people(cid, [org], gateway, pool)
    persons = await rows(
        pool, "select full_name, persona_key, source_type from person where org_id = %s", (org,)
    )
    assert persons == [("Jelena Kovač", "owner", "org_social")]
