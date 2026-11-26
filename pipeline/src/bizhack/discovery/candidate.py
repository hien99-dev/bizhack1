"""S2 input: a Google Maps Place normalised into an org candidate (names, keys, site, phones, contacts).

Pure functions; no I/O. The repository (bizhack.discovery.repo) writes candidates to the schema.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from bizhack.countries import CountryPack
from bizhack.email.classify import classify_email
from bizhack.email.extract import normalise_email
from bizhack.gateway.adapters.kaix import Place
from bizhack.lexicon.model import IcpEntry, IcpMap, default_lexicon_dir, load_icp_map
from bizhack.normalise import (
    classify_url,
    detect_script,
    is_shared_host,
    name_keys,
    org_name_key,
    parse_social,
    site_key,
    to_e164,
)

ADAPTER_NAME = "kaix_maps"
LICENCE = "google-maps-derived"
SOCIAL_PLATFORMS = frozenset({"facebook", "instagram", "linkedin", "tiktok", "youtube"})

# Google place types seen for each ICP (live kaix runs, 2026-11-26) on top of the icp_nace.yaml
# dataforseo / overture category slugs. NEGATIVE: places a search term finds that are not the ICP
# ('igraonica' also means a gaming room: video_arcade / internet_cafe).
EXTRA_POSITIVE_TYPES: dict[str, frozenset[str]] = {
    "play_centre": frozenset(
        {"children_amusement_center", "indoor_playground", "childrens_club", "playground", "amusement_center"}
    ),
    "hotel": frozenset({"hotel", "resort_hotel", "extended_stay_hotel"}),
}
NEGATIVE_TYPES: dict[str, frozenset[str]] = {
    "play_centre": frozenset({"video_arcade", "internet_cafe"}),
}

DEFAULT_PRIOR_WEIGHTS: dict[str, float] = {
    "base": 0.10,
    "own_website": 0.25,
    "instagram": 0.20,
    "email": 0.15,
    "rating": 0.05,  # rating >= 4.0
    "reviews": 0.05,  # min(reviews / 100, 1)
    "icp_fit": 0.20,
    "off_icp_factor": 0.3,  # multiplier when the place types say "not this ICP"
}

FitBand = Literal["fit", "weak", "off"]


@dataclass(frozen=True, slots=True)
class SocialLink:
    platform: str
    handle: str
    url: str
    method: str  # gmaps_website | site_link | fb_page_link | vendor_contacts
    score: float


@dataclass(frozen=True, slots=True)
class ContactCandidate:
    channel: Literal["email", "phone"]
    value: str
    value_norm: str
    provenance: str  # org_published | vendor:kaix
    source_url: str | None
    email_class: str | None = None


@dataclass(frozen=True)
class OrgCandidate:
    country: str
    name_orig: str
    script: str | None
    name_latn: str
    key_ascii_dj: str
    key_ascii_d: str
    key_digraph: str
    match_key: str  # org_name_key: legal forms stripped, used for name comparisons
    acronym_keys: tuple[str, ...]
    legal_form: str | None
    icp_class: str | None
    icp_types: tuple[str, ...]
    city: str | None
    address: str | None
    lat: float | None
    lng: float | None
    website_url: str | None
    website_domain: str | None
    site_key: str | None
    has_own_domain: bool | None
    phones_e164: tuple[str, ...]
    place_id: str | None
    cid: str | None
    status: Literal["active", "closed"]
    socials: tuple[SocialLink, ...]
    contacts: tuple[ContactCandidate, ...]
    icp_fit: float
    fit_band: FitBand
    priority: float
    source_key: str
    payload: dict[str, Any] = field(repr=False)

    @property
    def payload_hash(self) -> str:
        return hashlib.sha256(
            json.dumps(self.payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()

    @property
    def has_instagram(self) -> bool:
        return any(s.platform == "instagram" for s in self.socials)

    @property
    def has_email(self) -> bool:
        return any(c.channel == "email" for c in self.contacts)


_ICP_MAP: IcpMap | None = None


def icp_map() -> IcpMap:
    global _ICP_MAP
    if _ICP_MAP is None:
        _ICP_MAP = load_icp_map(default_lexicon_dir() / "icp_nace.yaml")
    return _ICP_MAP


def _slugs(entry: IcpEntry) -> frozenset[str]:
    return frozenset(s.lower() for s in (*entry.dataforseo_categories, *entry.overture_categories))


def icp_fit(place: Place, icp_key: str, entry: IcpEntry | None = None) -> float:
    """How well a place fits an ICP, from -1 (types say it is something else) to 1.

    Google place types (primary 1.0, secondary 0.7) against the ICP's category slugs, localised
    categories and the name against the ICP's multilingual name terms (0.8 / 0.5). A negative type
    (e.g. video_arcade for play_centre) gives -1 unless a primary positive type is also present.
    """
    entry = entry or icp_map().icps.get(icp_key)
    positive = EXTRA_POSITIVE_TYPES.get(icp_key, frozenset())
    if entry is not None:
        positive = positive | _slugs(entry)
    primary = (place.primary_type or "").lower()
    types = {t.lower() for t in place.place_types}
    score = 0.0
    if primary in positive:
        score = 1.0
    elif types & positive:
        score = 0.7
    if entry is not None:
        if any(entry.matches_name(c) for c in place.categories):
            score = max(score, 0.8)
        if entry.matches_name(place.name):
            score = max(score, 0.5)
    if primary in NEGATIVE_TYPES.get(icp_key, frozenset()) and score < 1.0:
        return -1.0
    return score


def fit_band(fit: float) -> FitBand:
    return "off" if fit < 0 else "fit" if fit >= 0.7 else "weak"


def prior_priority(
    *,
    has_own_domain: bool,
    has_instagram: bool,
    has_email: bool,
    rating: float | None,
    reviews: int | None,
    fit: float,
    weights: Mapping[str, float] | None = None,
) -> float:
    """Release priority in [0, 1] from cheap signals (S4 prior; no LLM)."""
    w = {**DEFAULT_PRIOR_WEIGHTS, **(weights or {})}
    score = w["base"]
    score += w["own_website"] * has_own_domain + w["instagram"] * has_instagram + w["email"] * has_email
    score += w["rating"] * (rating is not None and rating >= 4.0)
    score += w["reviews"] * min((reviews or 0) / 100, 1.0)
    score += w["icp_fit"] * max(fit, 0.0)
    if fit < 0:
        score *= w["off_icp_factor"]
    return round(min(max(score, 0.0), 1.0), 4)


def _website(url: str | None) -> tuple[str | None, str | None, bool | None, SocialLink | None]:
    """(website_url, site_key, has_own_domain, social link when the 'website' is a social profile)."""
    if not url:
        return None, None, None, None
    kind = classify_url(url)
    if kind == "website":
        key = site_key(url)
        own = bool(key) and "/" not in key and not is_shared_host(key)
        return url, key, own, None
    ref = parse_social(url)
    if ref and ref.kind == "profile" and ref.handle and ref.platform in SOCIAL_PLATFORMS:
        return None, None, False, SocialLink(ref.platform, ref.handle, url, "gmaps_website", 0.9)
    return None, None, False, None


def _social_links(place: Place, website_link: SocialLink | None) -> tuple[SocialLink, ...]:
    if place.contacts_status == "scraped":
        method, score = "site_link", 0.8
    elif place.contacts_status == "skipped":
        method, score = "fb_page_link", 0.7  # the listed website is a social page; links from its About
    else:
        method, score = "vendor_contacts", 0.5
    links: dict[tuple[str, str], SocialLink] = {}
    if website_link is not None:
        links[(website_link.platform, website_link.handle)] = website_link
    for url in place.socials:
        ref = parse_social(url)
        if ref is None or ref.kind != "profile" or not ref.handle or ref.platform not in SOCIAL_PLATFORMS:
            continue
        links.setdefault((ref.platform, ref.handle), SocialLink(ref.platform, ref.handle, url, method, score))
    return tuple(links.values())


def _contacts(
    place: Place,
    pack: CountryPack,
    *,
    site: str | None,
    own_domain: bool,
    website_url: str | None,
    phones: Iterable[tuple[str, str]],
) -> tuple[ContactCandidate, ...]:
    out: list[ContactCandidate] = []
    seen: set[tuple[str, str]] = set()
    for raw in place.emails:
        email = normalise_email(raw)
        if email is None or ("email", email) in seen:
            continue
        seen.add(("email", email))
        cls = classify_email(
            email, site if own_domain else None, org_name=place.name, lang=pack.normalise_lang
        )
        published = own_domain and cls.domain_matches_org and place.contacts_status == "scraped"
        out.append(
            ContactCandidate(
                "email",
                raw.strip(),
                email,
                "org_published" if published else "vendor:kaix",
                website_url if published else (place.google_maps_url or website_url),
                cls.email_class,
            )
        )
    for raw, e164 in phones:
        if ("phone", e164) in seen:
            continue
        seen.add(("phone", e164))
        out.append(ContactCandidate("phone", raw, e164, "vendor:kaix", place.google_maps_url))
    return tuple(out)


def source_payload(place: Place, icp_key: str, area_key: str | None) -> dict[str, Any]:
    """Whitelisted source_record payload: the trimmed actor fields plus the search context."""
    return {**place.raw, "_search": {"icp": icp_key, "area": area_key, "query": place.matched_query}}


def candidate_from_place(
    place: Place,
    pack: CountryPack,
    icp_key: str,
    *,
    also_icps: Iterable[str] = (),
    area_key: str | None = None,
    weights: Mapping[str, float] | None = None,
) -> OrgCandidate:
    """Normalise one place found by an ICP search in a country."""
    lang = pack.normalise_lang
    keys = name_keys(place.name, lang)
    org_key = org_name_key(place.name, pack.code)
    script = detect_script(place.name)
    entries = icp_map().icps
    entry = entries.get(icp_key)
    fit = icp_fit(place, icp_key, entry)
    icp_types = [icp_key] + [k for k in also_icps if k != icp_key and icp_fit(place, k) >= 0.7]
    website_url, site, own, website_link = _website(place.website)
    phones: list[tuple[str, str]] = []
    for raw in place.phones:
        e164 = to_e164(raw, pack.phone_region)
        if e164 and all(e164 != p for _, p in phones):
            phones.append((raw, e164))
    socials = _social_links(place, website_link)
    contacts = _contacts(place, pack, site=site, own_domain=bool(own), website_url=website_url, phones=phones)
    has_email = any(c.channel == "email" for c in contacts)
    priority = prior_priority(
        has_own_domain=bool(own),
        has_instagram=any(s.platform == "instagram" for s in socials),
        has_email=has_email,
        rating=place.rating,
        reviews=place.reviews_count,
        fit=fit,
        weights=weights,
    )
    domain = place.website_domain.lower() if (website_url and place.website_domain) else None
    icp_class = entry.icp_class if entry is not None and entry.icp_class != "mixed" else None
    return OrgCandidate(
        country=pack.code,
        name_orig=place.name,
        script=None if script == "none" else script,
        name_latn=keys["name_latn"],
        key_ascii_dj=keys["key_ascii_dj"],
        key_ascii_d=keys["key_ascii_d"],
        key_digraph=keys["key_digraph"],
        match_key=org_key.key,
        acronym_keys=org_key.acronyms,
        legal_form=org_key.legal_forms[0] if org_key.legal_forms else None,
        icp_class=icp_class,
        icp_types=tuple(dict.fromkeys(icp_types)),
        city=place.city,
        address=place.address,
        lat=place.lat,
        lng=place.lng,
        website_url=website_url,
        website_domain=domain or (site if own else None),
        site_key=site,
        has_own_domain=own,
        phones_e164=tuple(p for _, p in phones),
        place_id=place.place_id,
        cid=place.cid,
        status="closed" if place.business_status == "CLOSED_PERMANENTLY" else "active",
        socials=socials,
        contacts=contacts,
        icp_fit=fit,
        fit_band=fit_band(fit),
        priority=priority,
        source_key=place.place_id
        or (f"cid:{place.cid}" if place.cid else f"{place.name}|{place.lat}|{place.lng}"),
        payload=source_payload(place, icp_key, area_key),
    )
