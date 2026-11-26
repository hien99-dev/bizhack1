"""S8 social evidence: Instagram profiles + latest posts (Apify ``apify/instagram-profile-scraper``).

Input and output follow the actor's input schema and dataset schema (default build, read
2026-11-26) and a live run: input ``usernames`` (names, IDs or profile URLs); each dataset item is a
profile with ``username``, ``fullName``, ``biography``, ``externalUrl`` / ``externalUrls``,
``businessCategoryName``, ``isBusinessAccount``, ``followersCount``, ``latestPosts`` (about 12, each
with ``caption``, ``timestamp``, ``url``, ``alt``, ...) or, for a missing profile, ``error``
('not_found') + ``errorDescription``. The dataset schema has NO business e-mail / phone fields:
``business_email`` comes from the bio text unless an item carries one of the e-mail keys below.

Pricing (pay per event): $0.0026 per profile on FREE, $0.0023 on Starter (BRONZE); profiles that
were not found are not charged (live run); the actor's minimal maxTotalChargeUsd is $0.0026.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from bizhack.email.extract import extract_emails, normalise_email
from bizhack.gateway.adapters.apify import ApifyActorAdapter, actor_path
from bizhack.gateway.adapters.base import AdapterResponse
from bizhack.gateway.adapters.kaix import ppe_cost, run_payload
from bizhack.gateway.types import Capability
from bizhack.normalise.web import parse_social

IG_ACTOR = "apify~instagram-profile-scraper"
PRICE_PER_PROFILE = 0.0026  # FREE tier
MIN_CHARGE_USD = 0.0026  # pricingInfos.minimalMaxTotalChargeUsd
PROFILE_EVENT = "profile"
MAX_USERNAMES = 50

# Not in the documented dataset schema; read only if an item has them (other IG actors use these names).
_EMAIL_KEYS = ("businessEmail", "publicEmail", "business_email", "public_email")
_PHONE_KEYS = ("businessPhoneNumber", "publicPhoneNumber", "contactPhoneNumber", "business_phone_number")
_HANDLE_RE = re.compile(r"^[a-z0-9._]{1,30}$")
RAW_FIELDS = (
    "id", "username", "url", "fullName", "biography", "externalUrl", "externalUrls", "followersCount",
    "followsCount", "postsCount", "isBusinessAccount", "businessCategoryName", "private", "verified",
    "fbid", "facebookPage", "businessAddress", "inputUrl", "error", "errorDescription",
)  # fmt: skip


def normalise_ig_handle(value: str) -> str | None:
    """'@Time2Play', 'time2play', 'https://www.instagram.com/time2play/' -> 'time2play'; None if invalid."""
    text = (value or "").strip()
    if not text:
        return None
    if "/" in text or "instagram" in text.lower():
        ref = parse_social(text if "://" in text else f"https://{text}")
        return ref.handle if ref and ref.platform == "instagram" and ref.kind == "profile" else None
    handle = text.lstrip("@").lower()
    return handle if _HANDLE_RE.match(handle) else None


class IgProfileRequest(BaseModel):
    """Profiles to fetch in one run (1..50 handles, normalised and deduplicated)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    usernames: tuple[str, ...] = Field(min_length=1, max_length=MAX_USERNAMES)
    max_charge_usd: float | None = Field(default=None, gt=0)

    @field_validator("usernames", mode="before")
    @classmethod
    def _handles(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = [v]
        out: list[str] = []
        for raw in v or ():
            handle = normalise_ig_handle(str(raw))
            if handle is None:
                raise ValueError(f"not an Instagram handle or profile URL: {raw!r}")
            out.append(handle)
        return tuple(dict.fromkeys(out))


class IgPost(BaseModel):
    id: str | None = None
    short_code: str | None = None
    url: str | None = None
    type: str | None = None
    caption: str = ""
    alt: str | None = None  # Instagram's automatic image description
    posted_at: datetime | None = None
    hashtags: list[str] = []
    mentions: list[str] = []
    is_pinned: bool = False


class IgProfile(BaseModel):
    username: str
    platform_id: str | None = None
    url: str | None = None
    full_name: str | None = None
    biography: str = ""
    external_url: str | None = None
    external_urls: list[str] = []  # every bio link (externalUrl first)
    business_email: str | None = None
    business_email_source: str | None = None  # 'profile_field' | 'bio'
    business_phone: str | None = None  # only when the item has an explicit phone field
    category: str | None = None
    followers: int | None = None
    follows: int | None = None
    posts_count: int | None = None
    is_business: bool | None = None
    is_private: bool | None = None
    verified: bool | None = None
    fb_id: str | None = None
    latest_posts: list[IgPost] = []
    error: str | None = None
    error_description: str | None = None
    raw: dict[str, Any] = {}

    @property
    def found(self) -> bool:
        return self.error is None

    @property
    def profile_url(self) -> str:
        return self.url or f"https://www.instagram.com/{self.username}/"

    @property
    def last_post_at(self) -> datetime | None:
        dates = [p.posted_at for p in self.latest_posts if p.posted_at is not None]
        return max(dates) if dates else None


def _str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int(value: Any) -> int | None:
    return int(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _when(value: Any) -> datetime | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return datetime.fromtimestamp(float(value), tz=UTC)
    text = _str(value)
    if text is None:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _strs(value: Any) -> list[str]:
    return [s for s in (_str(v) for v in value) if s] if isinstance(value, list) else []


def map_ig_post(item: Mapping[str, Any]) -> IgPost:
    return IgPost(
        id=_str(item.get("id")),
        short_code=_str(item.get("shortCode")),
        url=_str(item.get("url")),
        type=_str(item.get("type")),
        caption=_str(item.get("caption")) or "",
        alt=_str(item.get("alt")),
        posted_at=_when(item.get("timestamp")),
        hashtags=_strs(item.get("hashtags")),
        mentions=_strs(item.get("mentions")),
        is_pinned=bool(item.get("isPinned")),
    )


def map_ig_item(item: Mapping[str, Any]) -> IgProfile | None:
    """One dataset item -> IgProfile (None without a username)."""
    username = normalise_ig_handle(_str(item.get("username")) or "")
    if username is None:
        return None
    links = [_str(item.get("externalUrl"))]
    for link in item.get("externalUrls") or []:
        if isinstance(link, Mapping):
            links.append(_str(link.get("url")))
    external = list(dict.fromkeys(u for u in links if u))
    bio = _str(item.get("biography")) or ""
    email, email_source = None, None
    for key in _EMAIL_KEYS:
        if found := normalise_email(_str(item.get(key)) or ""):
            email, email_source = found, "profile_field"
            break
    if email is None and (bio_emails := extract_emails(bio)):
        email, email_source = bio_emails[0], "bio"
    phone = next((p for p in (_str(item.get(k)) for k in _PHONE_KEYS) if p), None)
    posts = [map_ig_post(p) for p in item.get("latestPosts") or [] if isinstance(p, Mapping)]
    return IgProfile(
        username=username,
        platform_id=_str(item.get("id")),
        url=_str(item.get("url")),
        full_name=_str(item.get("fullName")),
        biography=bio,
        external_url=external[0] if external else None,
        external_urls=external,
        business_email=email,
        business_email_source=email_source,
        business_phone=phone,
        category=_str(item.get("businessCategoryName")),
        followers=_int(item.get("followersCount")),
        follows=_int(item.get("followsCount")),
        posts_count=_int(item.get("postsCount")),
        is_business=_bool(item.get("isBusinessAccount")),
        is_private=_bool(item.get("private")),
        verified=_bool(item.get("verified")),
        fb_id=_str(item.get("fbid")),
        latest_posts=posts,
        error=_str(item.get("error")),
        error_description=_str(item.get("errorDescription")),
        raw={k: item[k] for k in RAW_FIELDS if k in item},
    )


def map_ig_items(items: Iterable[Any]) -> list[IgProfile]:
    out: dict[str, IgProfile] = {}
    for item in items:
        if isinstance(item, Mapping) and (profile := map_ig_item(item)) is not None:
            prev = out.get(profile.username)
            if prev is None or (prev.error and not profile.error):
                out[profile.username] = profile
    return list(out.values())


class InstagramProfileAdapter:
    """Capability.SOCIAL_PROFILE adapter; request = IgProfileRequest, value = list[IgProfile].

    Route params: actor_id, price_per_profile (default 0.0026), cap_factor (1.5),
    min_charge_usd (0.0026), max_total_charge_usd, memory_mb, timeout_s.
    """

    name = "apify_instagram_profile"
    provider = "apify"
    version = "1"
    capability = Capability.SOCIAL_PROFILE

    def __init__(self, apify: ApifyActorAdapter, *, actor_id: str = IG_ACTOR) -> None:
        self._apify = apify
        self._actor_id = actor_id

    def estimate(self, request: IgProfileRequest, params: Mapping[str, Any]) -> float:
        return len(request.usernames) * float(params.get("price_per_profile", PRICE_PER_PROFILE))

    def charge_cap(self, request: IgProfileRequest, params: Mapping[str, Any]) -> float:
        if request.max_charge_usd:
            cap = float(request.max_charge_usd)
        elif params.get("max_total_charge_usd"):
            cap = float(params["max_total_charge_usd"])
        else:
            cap = self.estimate(request, params) * float(params.get("cap_factor", 1.5))
        return max(cap, float(params.get("min_charge_usd", MIN_CHARGE_USD)))

    async def call(self, request: IgProfileRequest, params: Mapping[str, Any]) -> AdapterResponse:
        actor = actor_path(str(params.get("actor_id", self._actor_id)))
        items, run = await self._apify.run_actor(
            actor,
            {"usernames": list(request.usernames)},
            max_total_charge_usd=self.charge_cap(request, params),
            params=params,
        )
        profiles = map_ig_items(items)
        found = sum(1 for p in profiles if p.found)
        price = float(params.get("price_per_profile", PRICE_PER_PROFILE))
        payload = await run_payload(self._apify, run.run_id)
        cost = ppe_cost(
            run, payload, event=PROFILE_EVENT, items=found, price_per_item=price, fallback_usd=found * price
        )
        return AdapterResponse(profiles, cost, found, "profiles", run.run_id)

    def from_cache(self, data: Any, request: IgProfileRequest) -> list[IgProfile]:
        return [IgProfile.model_validate(row) for row in data]
