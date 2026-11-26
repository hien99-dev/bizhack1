"""S8-lite against a migrated database: run_instagram -> social_profile / social_post / source_record /
contact_point, get_social_text and select_instagram_candidates."""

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

from bizhack.discovery import run_discovery
from bizhack.gateway import Capability, Gateway, InMemoryLedger, RouteTable
from bizhack.gateway.adapters import ApifyActorAdapter, InstagramProfileAdapter, Place
from bizhack.gateway.adapters.instagram import map_ig_items
from bizhack.gateway.adapters.kaix import map_kaix_items
from bizhack.gateway.testing import FakeAdapter
from bizhack.social import get_social_text, run_instagram, select_instagram_candidates

pytestmark = pytest.mark.db

ROOT = Path(__file__).parent / "fixtures"
PLACES = map_kaix_items(json.loads((ROOT / "discovery" / "kaix_novi_sad_play_centre.json").read_text()))
IG_ITEMS = json.loads((ROOT / "social" / "ig_profiles_novi_sad.json").read_text())
IG_RUN = json.loads((ROOT / "social" / "ig_run_succeeded.json").read_text())
ROUTES = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/y"})
API = "https://api.apify.com/v2"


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


def q(url: str, sql: str, *args: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(url) as conn:
        return conn.execute(sql, args).fetchall()


def execute(url: str, sql: str, *args: Any) -> None:
    with psycopg.connect(url) as conn:
        conn.execute(sql, args)


async def discovered(pool: AsyncConnectionPool, url: str, places: list[Place]) -> UUID:
    """A campaign whose Novi Sad play-centre sweep returned ``places``."""
    with psycopg.connect(url) as conn:
        cid = conn.execute(
            """insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd, areas,
                                     max_places, personas)
               values ('RS pilot', 'RS', '{play_centre}', 'kids events', 10, 5, '{Novi Sad}', 10, %s)
               returning id""",
            [Jsonb(["owner"])],
        ).fetchone()[0]  # type: ignore[index]
    fake = FakeAdapter("kaix_maps", provider="apify", capability=Capability.DISCOVERY, outcomes=[places])
    await run_discovery(cid, Gateway(ROUTES, {"kaix_maps": fake}, InMemoryLedger(), sleep=_noop), pool)
    return cid


def org_id(url: str, handle: str) -> UUID:
    return q(url, "select org_id from social_profile where platform = 'instagram' and handle = %s", handle)[
        0
    ][0]


async def test_fetch_verify_store_and_read_back(db) -> None:
    pool, url = db
    t2p = next(p for p in PLACES if p.name.startswith("Time 2 Play"))
    cid = await discovered(pool, url, [t2p])
    oid = org_id(url, "time2play.igraonica")
    assert await select_instagram_candidates(cid, pool) == [oid]
    async with httpx.AsyncClient() as client:
        adapter = InstagramProfileAdapter(ApifyActorAdapter(client, "apify-token", sleep=_noop))
        ledger = InMemoryLedger()
        gw = Gateway(ROUTES, {adapter.name: adapter}, ledger, sleep=_noop)
        with respx.mock(assert_all_called=True) as mock:
            start = mock.post(f"{API}/acts/apify~instagram-profile-scraper/runs").mock(
                return_value=httpx.Response(201, json=IG_RUN)
            )
            mock.get(f"{API}/actor-runs/igRunFixture01").mock(return_value=httpx.Response(200, json=IG_RUN))
            mock.get(f"{API}/datasets/igDatasetFixture01/items").mock(
                return_value=httpx.Response(
                    200, json=[i for i in IG_ITEMS if i["username"] == "time2play.igraonica"]
                )
            )
            report = await run_instagram(cid, [oid], gw, pool)
    assert json.loads(start.calls[0].request.content) == {"usernames": ["time2play.igraonica"]}
    assert (report.requested, report.found, report.accepted, report.posts_stored, report.runs) == (
        1,
        1,
        1,
        4,
        1,
    )
    assert report.cost_usd == pytest.approx(0.0026) and ledger.records[0].stage == "S8"
    [row] = q(
        url,
        """select platform_id, followers, match_method, match_score, fetched_at is not null,
                  expires_at > now() + interval '80 days', payload_key like 'source_record:%%', last_post_at
           from social_profile where handle = 'time2play.igraonica' and platform = 'instagram'""",
    )
    assert row[:6] == ("13284031530", 3093, "site_links_profile", pytest.approx(0.9), True, True)
    assert row[6] is True and row[7].isoformat().startswith("2026-11-17")
    [(kind, licence, payload)] = q(
        url, "select kind, licence, payload from source_record where adapter = 'apify_instagram_profile'"
    )
    assert (kind, licence) == ("social", "instagram-public-profile") and payload[
        "username"
    ] == "time2play.igraonica"
    posts = q(url, "select url, posted_at, text_masked, ocr_masked from social_post order by posted_at desc")
    assert (
        len(posts) == 4 and posts[0][2].startswith("🎈 Svaki rođendan") and posts[0][3].startswith("Video by")
    )
    # the bio phone is the Maps phone: no duplicate contact, the first provenance stays
    assert q(url, "select provenance from contact_point where org_id = %s and channel = 'phone'", oid) == [
        ("vendor:kaix",)
    ]
    assert q(url, "select cost_usd > 0 from campaign_org where org_id = %s", oid) == [(True,)]

    social = await get_social_text(oid, pool)
    assert [b.kind for b in social.blocks] == ["bio", "post", "post", "post", "post"]
    assert social.match_score == pytest.approx(0.9) and social.blocks[0].title.startswith(
        "@time2play.igraonica"
    )
    assert "Igraonica i rođendaonica" in social.blocks[0].text
    assert social.blocks[1].url.startswith("https://www.instagram.com/p/") and social.blocks[1].alt
    assert "[instagram post 2026-11-17]" in social.text
    assert len((await get_social_text(oid, pool, max_posts=1)).blocks) == 2

    again = await run_instagram(cid, [oid], gw, pool)  # fetched just now -> skipped, no new run
    assert (again.skipped_fresh, again.runs, again.requested) == (1, 0, 0)


async def test_unverified_not_found_contacts_and_budget(db) -> None:
    pool, url = db
    lounge = next(p for p in PLACES if p.name == "Igraonica Lounge and Play")
    bambino = next(p for p in PLACES if p.name.startswith("Bambino"))
    cid = await discovered(pool, url, [lounge, bambino])
    lounge_id = q(url, "select id from org where name_orig = 'Igraonica Lounge and Play'")[0][0]
    bambino_id = q(url, "select id from org where name_orig like 'Bambino%%'")[0][0]
    # handles found some other way (not on the org's site): only link-graph evidence can accept them
    execute(
        url,
        "insert into social_profile (org_id, platform, handle, match_method, match_score) values"
        " (%s, 'instagram', 'time2play.igraonica', 'serp', 0.4),"
        " (%s, 'instagram', 'bizhack_nonexistent_probe_x9q', 'serp', 0.4)",
        lounge_id,
        bambino_id,
    )
    profiles = map_ig_items(IG_ITEMS)
    with_email = [
        p.model_copy(update={"biography": p.biography + "\nkontakt@bambinons.com"}) if p.found else p
        for p in profiles
    ]
    fake = FakeAdapter("apify_instagram_profile", provider="apify", capability=Capability.SOCIAL_PROFILE,
                       outcomes=[with_email], cost_usd=0.0026)  # fmt: skip
    gw = Gateway(ROUTES, {fake.name: fake}, InMemoryLedger(), sleep=_noop)
    report = await run_instagram(cid, [lounge_id, bambino_id], gw, pool, batch_size=10)
    assert sorted(fake.calls[0][0].usernames) == ["bizhack_nonexistent_probe_x9q", "time2play.igraonica"]
    assert (report.found, report.not_found, report.accepted, report.unverified) == (1, 1, 0, 1)
    rows = dict(q(url, "select handle, match_method from social_profile where platform = 'instagram'"))
    assert rows == {"time2play.igraonica": "unverified", "bizhack_nonexistent_probe_x9q": "not_found"}
    assert q(url, "select count(*) from contact_point where provenance = 'org_social'") == [
        (0,)
    ]  # not accepted
    assert (await get_social_text(lounge_id, pool)).empty
    assert not (await get_social_text(lounge_id, pool, min_match_score=0)).empty
    assert await select_instagram_candidates(cid, pool) == [lounge_id]  # not_found is excluded

    # the lounge's phone shows up in the bio -> accepted, bio e-mail stored as an org_social contact
    lounge_phone = q(url, "select phones_e164[1] from org where id = %s", lounge_id)[0][0]
    accepted = [
        p.model_copy(
            update={"biography": f"Pozovite {lounge_phone}", "business_email": "info@lounge-play.rs"}
        )
        for p in profiles
    ]
    gw2 = Gateway(
        ROUTES, {fake.name: FakeAdapter(fake.name, provider="apify", outcomes=[accepted])}, InMemoryLedger()
    )
    report2 = await run_instagram(cid, [lounge_id], gw2, pool, force=True)
    assert (report2.accepted, report2.contacts_added) == (1, 1)
    social_contacts = q(
        url,
        "select channel, value_norm, provenance, email_class from contact_point"
        " where provenance = 'org_social'",
    )
    assert social_contacts == [("email", "info@lounge-play.rs", "org_social", "role")]
    assert q(url, "select match_method from social_profile where handle = 'time2play.igraonica'") == [
        ("phone_match",)
    ]

    execute(url, "update campaign set budget_usd = 0 where id = %s", cid)
    priced = FakeAdapter(fake.name, provider="apify", outcomes=[accepted], est_usd=0.0026)
    gw3 = Gateway(ROUTES, {fake.name: priced}, InMemoryLedger())
    blocked = await run_instagram(cid, [lounge_id], gw3, pool, force=True)
    assert blocked.stopped == "budget" and blocked.runs == 0 and priced.calls == []
