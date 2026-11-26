"""S2: Place -> OrgCandidate normalisation and the merge / branch / new decision (pure)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from bizhack.countries import get_pack
from bizhack.discovery import (
    ExistingOrg,
    candidate_from_place,
    haversine_m,
    icp_fit,
    name_similarity,
    prior_priority,
    resolve,
)
from bizhack.gateway.adapters.kaix import Place, map_kaix_items

FIXTURES = Path(__file__).parent / "fixtures" / "discovery"
PLACES = {
    p.name: p for p in map_kaix_items(json.loads((FIXTURES / "kaix_novi_sad_play_centre.json").read_text()))
}
RS = get_pack("RS")
NOVI_SAD = (45.2551, 19.8451)


def cand(name: str = "Igraonica Kockica", *, icp: str = "play_centre", **kw):
    base = {"name": name, "lat": NOVI_SAD[0], "lng": NOVI_SAD[1], "country_code": "RS"}
    return candidate_from_place(Place(**{**base, **kw}), RS, icp)


def org(
    name: str = "Igraonica Kockica", *, lat: float | None = NOVI_SAD[0], lng: float | None = NOVI_SAD[1], **kw
):
    return ExistingOrg(
        id=kw.pop("id", uuid4()), name_orig=name, country=kw.pop("country", "RS"), lat=lat, lng=lng, **kw
    )


def offset(metres_north: float) -> float:
    return NOVI_SAD[0] + metres_north / 111_195


# --------------------------------------------------------------------------- candidates


def test_candidate_from_live_place() -> None:
    c = candidate_from_place(
        PLACES["Time 2 Play Igraonica i Rođendaonica"], RS, "play_centre", area_key="novi_sad"
    )
    assert c.country == "RS" and c.script == "Latn" and c.icp_class == "private"
    assert c.match_key == "time 2 play igraonica i rodjendaonica"
    assert c.website_url == "https://time2play.rs/" and c.site_key == "time2play.rs" and c.has_own_domain
    assert c.phones_e164 == ("+381661000006",)
    assert [(s.platform, s.handle, s.method) for s in c.socials] == [
        ("instagram", "time2play.igraonica", "site_link"),
        ("facebook", "time2play.igraonica", "site_link"),
    ]
    emails = [x for x in c.contacts if x.channel == "email"]
    assert [(e.value_norm, e.provenance, e.email_class) for e in emails] == [
        ("kontakt.6@gmail.com", "vendor:kaix", "org_freemail")  # free-mail: kept, flagged by class
    ]
    phones = [x for x in c.contacts if x.channel == "phone"]
    assert phones[0].value_norm == "+381661000006" and phones[0].provenance == "vendor:kaix"
    assert c.icp_fit == 1.0 and c.fit_band == "fit" and c.status == "active"
    assert c.source_key == "ChIJZdILQ70RW0cROQK66YgaGUw" and c.payload["_search"]["area"] == "novi_sad"
    assert c.priority > 0.8 and len(c.payload_hash) == 64


def test_social_only_website_and_no_website() -> None:
    crash = candidate_from_place(PLACES['PS5 Igraonica "Crash"'], RS, "play_centre")
    assert crash.website_url is None and crash.site_key is None and crash.has_own_domain is False
    assert [(s.platform, s.handle, s.method) for s in crash.socials] == [
        ("facebook", "igraonicacrash", "gmaps_website")
    ]
    assert crash.fit_band == "off" and crash.icp_fit == -1.0  # video_arcade: 'igraonica' = gaming room
    gaming = candidate_from_place(PLACES["Playground Gaming Center"], RS, "play_centre")
    assert gaming.fit_band == "off"
    lounge = candidate_from_place(PLACES["Igraonica Lounge and Play"], RS, "play_centre")
    assert lounge.website_url is None and lounge.socials == () and lounge.fit_band == "fit"
    assert crash.priority < lounge.priority


def test_org_published_email_needs_own_domain_and_scraped_site() -> None:
    c = cand(website="https://kockica.rs/kontakt", website_domain="kockica.rs", contacts_status="scraped",
             emails=["Info@Kockica.rs", "kockica.igraonica@gmail.com", "info@kockica.rs"])  # fmt: skip
    emails = {
        e.value_norm: (e.provenance, e.email_class, e.source_url) for e in c.contacts if e.channel == "email"
    }
    assert emails == {
        "info@kockica.rs": ("org_published", "role", "https://kockica.rs/kontakt"),
        "kockica.igraonica@gmail.com": ("vendor:kaix", "org_freemail", "https://kockica.rs/kontakt"),
    }
    shared = cand(
        website="https://kockica.wixsite.com/site", contacts_status="scraped", emails=["info@kockica.rs"]
    )
    assert shared.site_key == "kockica.wixsite.com" and shared.has_own_domain is False
    assert shared.contacts[0].provenance == "vendor:kaix"
    failed = cand(
        website="https://kockica.rs/", contacts_status="failed", socials=["https://instagram.com/kockica"]
    )
    assert failed.socials[0].method == "vendor_contacts" and failed.socials[0].score == 0.5


def test_cyrillic_names_get_latin_keys() -> None:
    c = cand("Хотел „Војводина“ д.о.о.", icp="hotel", primary_type="hotel")
    assert c.script == "Cyrl" and c.name_latn == "Hotel „Vojvodina“ d.o.o."
    assert c.match_key == "hotel vojvodina" and c.legal_form == "doo"
    assert c.icp_types == ("hotel",) and c.fit_band == "fit"


def test_icp_fit_and_priority() -> None:
    play = Place(name="Kids club", primary_type="childrens_club", categories=["Дечји клуб"])
    assert icp_fit(play, "play_centre") == 1.0
    assert icp_fit(Place(name="X", place_types=["amusement_center"]), "play_centre") == 0.7
    assert icp_fit(Place(name="X", categories=["Дечја играоница"]), "play_centre") == 0.8
    assert icp_fit(Place(name="Igraonica X"), "play_centre") == 0.5
    assert icp_fit(Place(name="Hotel X", primary_type="hotel"), "play_centre") == 0.0
    assert (
        icp_fit(
            Place(name="X", primary_type="video_arcade", place_types=["indoor_playground"]), "play_centre"
        )
        == -1
    )
    hotel = candidate_from_place(Place(name="Hotel Kids", primary_type="hotel", categories=["Играоница"]), RS,
                                 "hotel", also_icps=["play_centre", "hotel"])  # fmt: skip
    assert hotel.icp_types == ("hotel", "play_centre")
    top = prior_priority(
        has_own_domain=True, has_instagram=True, has_email=True, rating=4.5, reviews=300, fit=1
    )
    assert top == 1.0
    low = prior_priority(
        has_own_domain=False, has_instagram=False, has_email=False, rating=None, reviews=None, fit=-1
    )
    assert low == pytest.approx(0.03)
    flags = dict(has_own_domain=True, has_instagram=False, has_email=False, rating=None, reviews=None)
    assert prior_priority(**flags, fit=0, weights={"own_website": 0.5}) == pytest.approx(0.6)


# --------------------------------------------------------------------------- resolve


def test_place_id_and_cid_are_golden_keys() -> None:
    target = org("Completely different name", lat=44.0, lng=20.0, identifiers=frozenset({("PLACE_ID", "P1")}))
    d = resolve(cand(place_id="P1"), [org(), target])
    assert (d.action, d.org_id, d.method, d.score) == ("merge", target.id, "place_id", 1.0)
    by_cid = org("Other", identifiers=frozenset({("GMAPS_CID", "123")}))
    assert resolve(cand(cid="123"), [by_cid]).method == "cid"


def test_cyrillic_latin_twins_merge_when_near() -> None:
    latin = org("Hotel Vojvodina", lat=offset(40))
    d = resolve(cand("Хотел Војводина", icp="hotel"), [latin])
    assert (d.action, d.org_id, d.method) == ("merge", latin.id, "name+geo")
    assert d.distance_m == pytest.approx(40, abs=1)
    far = org("Hotel Vojvodina", lat=offset(5_000))
    assert resolve(cand("Хотел Војводина", icp="hotel"), [far]).action == "new"


def test_name_alone_never_merges() -> None:
    no_geo = org("Igraonica Kockica", lat=None, lng=None)
    assert resolve(cand(), [no_geo]).action == "new"
    assert resolve(cand(lat=None, lng=None), [org()]).action == "new"
    other_city = org("Igraonica Kockica", lat=44.8125, lng=20.4612)  # Belgrade
    assert resolve(cand(), [other_city]).action == "new"


def test_generic_names_in_one_building_stay_apart() -> None:
    mall = [org("Igraonica Bambino", lat=offset(20)), org("Igraonica", lat=offset(30))]
    assert resolve(cand("Igraonica Kockica"), mall).action == "new"
    assert resolve(cand("Igraonica"), [mall[0]]).action == "new"
    assert name_similarity(cand("Igraonica"), "Igraonica Bambino") < 88


def test_site_key_near_merges_far_is_a_chain_branch() -> None:
    head = org("Pixel Blox Beograd", lat=44.8125, lng=20.4612, site_key="pixel-blox.com", has_own_domain=True)
    c = candidate_from_place(PLACES["Igraonica i rodjendaonica Pixel Blox Novi Sad"], RS, "play_centre")
    assert c.lat is not None and c.lng is not None
    near = org(
        "Pixel Blox NS", lat=c.lat + 60 / 111_195, lng=c.lng, site_key="pixel-blox.com", has_own_domain=True
    )
    assert c.site_key == "pixel-blox.com"
    d_near = resolve(c, [head, near])
    assert (d_near.action, d_near.org_id, d_near.method) == ("merge", near.id, "site_key+geo")
    d_far = resolve(c, [head])
    assert (d_far.action, d_far.org_id, d_far.method) == ("branch", head.id, "chain:site_key")
    branch = org("Pixel Blox Niš", lat=43.32, lng=21.9, site_key="pixel-blox.com", has_own_domain=True,
                 parent_org_id=head.id, org_kind="location")  # fmt: skip
    assert resolve(c, [branch]).org_id == head.id  # branches hang off the chain root
    no_geo = org("Pixel Blox", lat=None, lng=None, site_key="pixel-blox.com", has_own_domain=True)
    assert resolve(c, [no_geo]).method == "site_key"


def test_shared_hosts_and_social_pages_are_not_site_keys() -> None:
    a = cand("Igraonica A", website="https://igraonica-a.wixsite.com/home")
    b = org("Igraonica B", lat=offset(5_000), site_key="igraonica-a.wixsite.com", has_own_domain=False)
    assert resolve(a, [b]).action == "new"
    fb = cand("Igraonica A", website="https://facebook.com/igraonica.a")
    assert fb.site_key is None and resolve(fb, [org("Igraonica B", lat=offset(5_000))]).action == "new"


def test_phones_need_corroboration() -> None:
    phone = "+381214000101"
    near_other_name = org("Hotel Park restoran", lat=offset(50), phones_e164=(phone,))
    d = resolve(cand("Hotel Park", icp="hotel", phones=["021 400 0101"]), [near_other_name])
    assert (d.action, d.method) == ("merge", "phone+geo")
    call_centre = org("Igraonica Zvezda", lat=offset(8_000), phones_e164=(phone,))
    assert resolve(cand("Igraonica Kockica", phones=["021 400 0101"]), [call_centre]).action == "new"
    same_brand = org("Igraonica Kockica", lat=offset(8_000), phones_e164=(phone,))
    d_chain = resolve(cand("Igraonica Kockica", phones=["021 400 0101"]), [same_brand])
    assert (d_chain.action, d_chain.method) == ("branch", "chain:phone+name")
    unknown_geo = org("Igraonica Kockica", lat=None, lng=None, phones_e164=(phone,))
    assert resolve(cand("Igraonica Kockica", phones=["021 400 0101"]), [unknown_geo]).method == "phone+name"


def test_best_key_wins_and_other_countries_are_ignored() -> None:
    by_name = org("Igraonica Kockica", lat=offset(10))
    by_id = org("Kockica d.o.o.", lat=offset(100), identifiers=frozenset({("PLACE_ID", "P9")}))
    assert resolve(cand(place_id="P9"), [by_name, by_id]).org_id == by_id.id
    foreign = org("Igraonica Kockica", country="HR", identifiers=frozenset({("PLACE_ID", "P9")}))
    assert resolve(cand(place_id="P9"), [foreign]).action == "new"


def test_haversine() -> None:
    assert haversine_m(45.0, 19.0, 45.0, 19.0) == 0
    assert haversine_m(45.2551, 19.8451, 44.8125, 20.4612) == pytest.approx(69_000, rel=0.03)  # NS - BG
