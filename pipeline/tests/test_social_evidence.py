"""S8-lite pure parts: Instagram evidence blocks and the link-graph acceptance check."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from bizhack.gateway.adapters.instagram import IgPost, IgProfile, map_ig_items
from bizhack.lexicon import verify_quote
from bizhack.social import (
    OrgLinks,
    SocialText,
    blocks_text,
    build_social_evidence,
    match_profile,
    profile_phones,
)

ITEMS = json.loads((Path(__file__).parent / "fixtures" / "social" / "ig_profiles_novi_sad.json").read_text())
PROFILES = {p.username: p for p in map_ig_items(ITEMS)}
T2P = PROFILES["time2play.igraonica"]


def links(**kw) -> OrgLinks:
    return OrgLinks(
        **{"org_id": uuid4(), "site_key": "time2play.rs", "has_own_domain": True, "phone_region": "RS", **kw}
    )


def test_blocks_are_verbatim_newest_first() -> None:
    blocks = build_social_evidence(T2P)
    assert [b.kind for b in blocks] == ["bio", "post", "post", "post", "post"]
    bio = blocks[0]
    assert bio.url == "https://www.instagram.com/time2play.igraonica" and bio.text == T2P.biography.strip()
    assert bio.title == "@time2play.igraonica · Time To Play Rođendaonica · Playground"
    dates = [b.posted_at for b in blocks[1:]]
    assert dates == sorted(dates, reverse=True)
    post = blocks[1]
    assert (
        post.url.startswith("https://www.instagram.com/p/") and post.alt and post.alt.startswith("Video by")
    )
    source = next(p.caption for p in T2P.latest_posts if p.url == post.url)
    assert verify_quote("Svaki rođendan krije jednu posebnu čaroliju", source)
    assert post.text == source.strip()


def test_raw_items_limits_and_clipping() -> None:
    raw = next(i for i in ITEMS if i["username"] == "time2play.igraonica")
    assert len(build_social_evidence(raw, max_posts=2)) == 3
    clipped = build_social_evidence(raw, max_chars=60)
    assert all(len(b.text) <= 60 for b in clipped)
    caption = T2P.latest_posts[0].caption
    first_post = next(b for b in clipped if b.kind == "post" and b.url == T2P.latest_posts[0].url)
    assert caption.startswith(first_post.text)  # a prefix stays a verbatim quote
    assert build_social_evidence(PROFILES["bizhack_nonexistent_probe_x9q"]) == []
    assert build_social_evidence({"username": "x", "biography": "", "latestPosts": [{"caption": "  "}]}) == []


def test_social_text_rendering() -> None:
    blocks = build_social_evidence(T2P, max_posts=1)
    text = blocks_text(blocks)
    assert text.startswith(
        "[instagram bio] https://www.instagram.com/time2play.igraonica\n@time2play.igraonica"
    )
    assert "[instagram post 2026-11-17] https://www.instagram.com/p/" in text
    st = SocialText(uuid4(), blocks, 0.9)
    assert not st.empty and len(st.urls) == 2 and st.text == text
    assert SocialText(None).empty and SocialText(None).text == ""


def test_link_graph_acceptance() -> None:
    assert match_profile(T2P, links(phones_e164=("+381661000006",))) == ("phone_match", 0.9)
    assert (
        match_profile(T2P, links(linked_handles=frozenset({"time2play.igraonica"}))).method
        == "site_links_profile"
    )
    unverified = match_profile(T2P, links())
    assert unverified == ("unverified", 0.2) and not unverified.accepted
    assert match_profile(PROFILES["bizhack_nonexistent_probe_x9q"], links()).method == "not_found"
    with_site = T2P.model_copy(update={"external_urls": ["https://www.time2play.rs/rodjendani"]})
    assert match_profile(with_site, links()) == ("bio_links_site", 1.0)
    assert match_profile(with_site, links()).accepted


def test_shared_hosts_and_other_phones_do_not_match() -> None:
    wix = IgProfile(username="a", external_urls=["https://kockica.wixsite.com/site"])
    assert (
        match_profile(wix, links(site_key="kockica.wixsite.com", has_own_domain=False)).method == "unverified"
    )
    linktree = IgProfile(username="a", external_urls=["https://linktr.ee/kockica"])
    assert match_profile(linktree, links(site_key="linktr.ee")).method == "unverified"
    assert match_profile(T2P, links(phones_e164=("+381214000101",))).method == "unverified"


def test_profile_phones() -> None:
    assert profile_phones(T2P, "RS") == ["+381661000006"]
    explicit = IgProfile(username="a", business_phone="021 400 0101", biography="Pozovite +381 66 1000006")
    assert profile_phones(explicit, "RS") == ["+381214000101", "+381661000006"]
    assert profile_phones(IgProfile(username="a", latest_posts=[IgPost(caption="066 1000006")]), "RS") == []
