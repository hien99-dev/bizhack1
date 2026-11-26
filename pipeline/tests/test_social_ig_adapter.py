"""InstagramProfileAdapter: handles, dataset items -> IgProfile, run lifecycle and cost (respx)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError

from bizhack.gateway import CallContext, Capability, Gateway, InMemoryLedger, RouteTable
from bizhack.gateway.adapters import ApifyActorAdapter, IgProfile, IgProfileRequest, InstagramProfileAdapter
from bizhack.gateway.adapters.instagram import map_ig_item, map_ig_items, normalise_ig_handle
from bizhack.gateway.factory import build_adapters
from bizhack.gateway.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures" / "social"
ITEMS = json.loads((FIXTURES / "ig_profiles_novi_sad.json").read_text(encoding="utf-8"))
RUN = json.loads((FIXTURES / "ig_run_succeeded.json").read_text(encoding="utf-8"))
API = "https://api.apify.com/v2"
RUNS_URL = f"{API}/acts/apify~instagram-profile-scraper/runs"
ROUTES = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/y"})


class Sleeps(list):
    async def __call__(self, seconds: float) -> None:
        self.append(seconds)


@pytest.mark.parametrize(
    ("raw", "handle"),
    [
        ("time2play.igraonica", "time2play.igraonica"),
        ("@Time2Play.Igraonica", "time2play.igraonica"),
        ("https://www.instagram.com/time2play.igraonica/", "time2play.igraonica"),
        ("instagram.com/time2play.igraonica?hl=sr", "time2play.igraonica"),
        ("https://www.instagram.com/p/Df2qurwxW-S/", None),  # a post, not a profile
        ("https://www.facebook.com/time2play", None),
        ("bad handle!", None),
        ("", None),
    ],
)
def test_handle_normalisation(raw: str, handle: str | None) -> None:
    assert normalise_ig_handle(raw) == handle


def test_request_dedupes_and_limits() -> None:
    req = IgProfileRequest(usernames=["@A_b", "a_b", "https://instagram.com/c.d/"])
    assert req.usernames == ("a_b", "c.d")
    assert IgProfileRequest(usernames="x").usernames == ("x",)
    with pytest.raises(ValidationError):
        IgProfileRequest(usernames=[])
    with pytest.raises(ValidationError):
        IgProfileRequest(usernames=[f"u{i}" for i in range(51)])
    with pytest.raises(ValidationError, match="not an Instagram handle"):
        IgProfileRequest(usernames=["https://www.instagram.com/p/xyz/"])


def test_live_items_map_to_profiles() -> None:
    profiles = {p.username: p for p in map_ig_items(ITEMS)}
    missing = profiles["bizhack_nonexistent_probe_x9q"]
    assert not missing.found and missing.error == "not_found" and missing.latest_posts == []
    t2p = profiles["time2play.igraonica"]
    assert t2p.found and t2p.platform_id == "13284031530" and t2p.full_name == "Time To Play Rođendaonica"
    assert t2p.category == "Playground" and t2p.is_business and t2p.is_private is False
    assert t2p.followers == 3093 and t2p.posts_count == 425
    assert "066 1000006" in t2p.biography and t2p.external_urls == [] and t2p.external_url is None
    assert t2p.business_email is None and t2p.business_phone is None  # not in the actor's schema
    assert len(t2p.latest_posts) == 4
    post = t2p.latest_posts[0]
    assert post.url == "https://www.instagram.com/p/Df2qurwxW-S/" and post.type == "Video"
    assert post.posted_at == datetime(2026, 11, 17, 19, 20, 56, tzinfo=UTC)
    assert post.caption.startswith("🎈 Svaki rođendan") and post.alt and post.alt.startswith("Video by")
    assert t2p.last_post_at == post.posted_at
    assert "latestPosts" not in t2p.raw and t2p.raw["biography"] == t2p.biography


def test_bio_links_and_emails() -> None:
    item = {
        "username": "Kockica.Igraonica",
        "biography": "Rođendani 🎉 pišite na kockica [at] gmail.com",
        "externalUrl": "https://kockica.rs/",
        "externalUrls": [
            {"url": "https://kockica.rs/"},
            {"url": "https://linktr.ee/kockica"},
            {"title": "x"},
        ],
        "latestPosts": [{"caption": None, "timestamp": 1764000000}, "junk"],
    }
    prof = map_ig_item(item)
    assert prof is not None and prof.username == "kockica.igraonica"
    assert prof.external_urls == ["https://kockica.rs/", "https://linktr.ee/kockica"]
    assert prof.business_email == "kockica@gmail.com" and prof.business_email_source == "bio"
    assert prof.latest_posts[0].caption == "" and prof.latest_posts[0].posted_at is not None
    explicit = map_ig_item(
        {**item, "businessEmail": "Info@Kockica.rs", "businessPhoneNumber": "+381 21 400 0101"}
    )
    assert explicit is not None and explicit.business_email == "info@kockica.rs"
    assert explicit.business_email_source == "profile_field" and explicit.business_phone == "+381 21 400 0101"
    assert map_ig_item({"username": None}) is None
    # a found profile wins over an error row for the same handle
    both = map_ig_items([{"username": "a", "error": "not_found"}, {"username": "a", "fullName": "A"}])
    assert len(both) == 1 and both[0].found


def test_estimate_and_cap() -> None:
    adapter = InstagramProfileAdapter(ApifyActorAdapter(httpx.AsyncClient(), "t"))
    params = ROUTES.resolve("social_profile", "instagram")[0].params
    req = IgProfileRequest(usernames=["a", "b"])
    assert adapter.estimate(req, params) == pytest.approx(0.0052)
    assert adapter.charge_cap(req, params) == pytest.approx(0.0078)
    assert (
        adapter.charge_cap(IgProfileRequest(usernames=["a"], max_charge_usd=0.001), params) == 0.0026
    )  # min


async def test_run_lifecycle_through_gateway() -> None:
    sleeps = Sleeps()
    async with httpx.AsyncClient() as client:
        adapter = InstagramProfileAdapter(ApifyActorAdapter(client, "apify-token", sleep=sleeps))
        ledger = InMemoryLedger()
        gw = Gateway(ROUTES, {adapter.name: adapter}, ledger, sleep=sleeps)
        req = IgProfileRequest(usernames=["time2play.igraonica", "bizhack_nonexistent_probe_x9q"])
        with respx.mock(assert_all_called=True) as mock:
            start = mock.post(RUNS_URL).mock(return_value=httpx.Response(201, json=RUN))
            mock.get(f"{API}/actor-runs/igRunFixture01").mock(return_value=httpx.Response(200, json=RUN))
            mock.get(f"{API}/datasets/igDatasetFixture01/items").mock(
                return_value=httpx.Response(200, json=ITEMS)
            )
            res = await gw.run(Capability.SOCIAL_PROFILE, "instagram", req, CallContext(stage="S8"))
    assert {p.username for p in res.value} == set(req.usernames)
    assert all(isinstance(p, IgProfile) for p in res.value)
    assert res.cost_usd == pytest.approx(0.0026)  # 1 profile charged, the missing one is free
    assert json.loads(start.calls[0].request.content) == {"usernames": list(req.usernames)}
    [row] = ledger.records
    assert (row.capability, row.purpose, row.units, row.unit_type) == (
        "social_profile",
        "instagram",
        1,
        "profiles",
    )


def test_factory_registers_instagram() -> None:
    built = build_adapters(Settings(_env_file=None, apify_token="tok"), httpx.AsyncClient())
    assert built["apify_instagram_profile"].capability == Capability.SOCIAL_PROFILE
    back = built["apify_instagram_profile"].from_cache(
        [p.model_dump(mode="json") for p in map_ig_items(ITEMS)], IgProfileRequest(usernames=["a"])
    )
    assert [p.username for p in back] == [p.username for p in map_ig_items(ITEMS)]
