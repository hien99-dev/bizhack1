"""S1 discovery: live Google Maps places via the Apify actor ``kaix/google-maps-places-scraper``.

Input and output follow the actor's published input schema and README (default build 0.2.77, read
2026-11-26 from ``GET /v2/acts/kaix~google-maps-places-scraper/builds/default``) and a live run
(Novi Sad, play centres, 10 places). Only documented fields are read; every field may be null.

Pricing (pay per event, ``pricingInfos`` from 2026-06-30): $0.00008 per place on FREE/BRONZE
($0.00006 from SILVER), $0.00005 per actor start per GB of memory, and the platform usage
(compute) is paid by the user. Filtered places are not billed. ``includeContacts`` (emails and
social profiles from the place's website / Facebook page) has no add-on fee. In the live run the
run object reported ``SUCCEEDED`` before the per-place events were accounted
(``chargedEventCounts['apify-default-dataset-item'] == 0``), so the adapter adds the places that
are not yet charged to ``usageTotalUsd``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bizhack.gateway.adapters.apify import ApifyActorAdapter, ApifyRun, actor_path
from bizhack.gateway.adapters.base import AdapterResponse, json_body, send
from bizhack.gateway.types import Capability

KAIX_ACTOR = "kaix~google-maps-places-scraper"
PRICE_PER_PLACE = 0.00008  # FREE / BRONZE tier, USD per dataset item
START_PRICE_PER_GB = 0.00005
COMPUTE_PER_PLACE = 0.0001  # platform usage estimate (live: ~$0.00012 for 10 places at 1 GB)
PLACE_EVENT = "apify-default-dataset-item"

# socialProfiles keys (README: up to 3 URLs each). WhatsApp entries are phone links, not profiles.
SOCIAL_KEYS = ("instagram", "facebook", "tiktok", "youtube", "linkedin", "twitter", "pinterest", "threads")

# Dataset fields kept in Place.raw (the rest: photos, reviews with reviewer names, popular times,
# menus, ... is dropped so cached values and source records stay small and free of personal data).
RAW_FIELDS = (
    "placeId", "cid", "dataId", "title", "categories", "primaryType", "primaryTypeDisplayName",
    "googleMapsTypeLabel", "placeTypes", "businessType", "formattedAddress", "shortAddress", "street",
    "city", "postalCode", "state", "countryCode", "area", "neighborhood", "latitude", "longitude",
    "phone", "phoneIntl", "phone2", "phoneIntl2", "website", "websiteDomain", "googleMapsUri", "emails",
    "socialProfiles", "contactsStatus", "rating", "reviewCount", "businessStatus", "matchedQuery", "rank",
    "description", "subtitle", "shortDescription", "isChain", "isClaimed", "isVerified", "parentPlaceId",
    "containingPlaceId", "locatedIn", "localName", "localLanguage", "plusCode", "priceRange", "meta",
)  # fmt: skip


class MapsSearchRequest(BaseModel):
    """One actor run: search terms over one area.

    Area, in the actor's precedence order: ``polygon`` (GeoJSON Polygon / MultiPolygon / Point ->
    customGeolocation), boundary fields (``country`` ISO code + ``city`` / ``county`` / ``state`` /
    ``postal_code``: searches the real administrative boundary), ``latitude`` + ``longitude`` (a
    square of ``radius_km`` around the point), or ``location`` free text (same square). The run
    fails when the actor cannot resolve the area.

    ``max_results`` covers all terms together (later terms do not run once it is reached) and is
    the billing bound; ``max_charge_usd`` becomes the run's ``maxTotalChargeUsd``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    search_terms: tuple[str, ...] = Field(min_length=1)
    country: str | None = None
    city: str | None = None
    county: str | None = None
    state: str | None = None
    postal_code: str | None = None
    location: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, gt=0, le=5000)
    polygon: dict[str, Any] | None = None
    language: str = "en"
    max_results: int = Field(default=100, ge=1, le=5000)
    include_contacts: bool = True
    skip_closed: bool = True
    website_filter: Literal["all", "withWebsite", "withoutWebsite"] = "all"
    title_match: Literal["all", "contains", "exact"] = "all"
    category_filters: tuple[str, ...] = ()
    min_rating: float | None = Field(default=None, ge=2, le=4.5)
    max_charge_usd: float | None = Field(default=None, gt=0)

    @field_validator("search_terms", "category_filters")
    @classmethod
    def _clean_terms(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(t.strip() for t in v if t and t.strip()))

    @model_validator(mode="after")
    def _area_ok(self) -> MapsSearchRequest:
        if not self.search_terms:
            raise ValueError("search_terms needs at least one non-empty term")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("give latitude and longitude together")
        boundary = any((self.city, self.county, self.state, self.postal_code))
        if boundary and not self.country:
            raise ValueError("boundary search (city / county / state / postal_code) needs country")
        if not (self.polygon or boundary or self.country or self.latitude is not None or self.location):
            raise ValueError(
                "a search needs an area: polygon, country/city boundary, coordinates or location"
            )
        if self.polygon is not None and self.polygon.get("type") not in ("Polygon", "MultiPolygon", "Point"):
            raise ValueError("polygon must be a GeoJSON Polygon, MultiPolygon or Point")
        return self


def kaix_input(request: MapsSearchRequest) -> dict[str, Any]:
    """Actor input (keys from the actor's input schema) for one request."""
    run_input: dict[str, Any] = {
        "searchTerms": list(request.search_terms),
        "maxResults": request.max_results,
        "language": request.language,
        "includeContacts": request.include_contacts,
        "skipClosedPlaces": request.skip_closed,
    }
    if request.website_filter != "all":
        run_input["websiteFilter"] = request.website_filter
    if request.title_match != "all":
        run_input["titleMatch"] = request.title_match
    if request.category_filters:
        run_input["categoryFilters"] = list(request.category_filters)
    if request.min_rating is not None:
        run_input["minRating"] = request.min_rating
    if request.polygon is not None:
        run_input["customGeolocation"] = dict(request.polygon)
    elif request.country:
        run_input["country"] = request.country
        for field, key in (
            ("city", "city"),
            ("county", "county"),
            ("state", "state"),
            ("postal_code", "postalCode"),
        ):
            if value := getattr(request, field):
                run_input[key] = value
    elif request.latitude is not None:
        run_input |= {"latitude": request.latitude, "longitude": request.longitude}
    else:
        run_input["location"] = request.location
    if request.radius_km is not None and request.polygon is None:
        run_input |= {"radius": request.radius_km, "radiusUnit": "km"}
    return run_input


class Place(BaseModel):
    """A normalised Google Maps place (all fields optional except the name)."""

    name: str
    categories: list[str] = []
    primary_type: str | None = None
    place_types: list[str] = []
    address: str | None = None
    street: str | None = None
    city: str | None = None
    postal_code: str | None = None
    state: str | None = None
    country_code: str | None = None
    lat: float | None = None
    lng: float | None = None
    phone: str | None = None  # international format when the actor gives it
    phones: list[str] = []  # every distinct phone string, international forms first
    website: str | None = None
    website_domain: str | None = None
    place_id: str | None = None
    cid: str | None = None
    data_id: str | None = None
    google_maps_url: str | None = None
    emails: list[str] = []
    socials: list[str] = []  # profile URLs found on the website / Facebook page (socialProfiles)
    contacts_status: str | None = None  # scraped | no_website | skipped | blocked | failed | None
    rating: float | None = None
    reviews_count: int | None = None
    business_status: str | None = None
    matched_query: str | None = None
    description: str | None = None
    is_chain: bool | None = None
    parent_place_id: str | None = None
    raw: dict[str, Any] = {}


def _str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _float(value: Any) -> float | None:
    try:
        return float(value) if value is not None and value != "" else None
    except (TypeError, ValueError):
        return None


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(s for s in (_str(v) for v in value) if s))


def map_kaix_item(item: Mapping[str, Any]) -> Place | None:
    """One dataset item -> Place (None when the item has no title)."""
    name = _str(item.get("title"))
    if name is None:
        return None
    phones = [p for p in (_str(item.get(k)) for k in ("phoneIntl", "phoneIntl2", "phone", "phone2")) if p]
    socials_by_kind = item.get("socialProfiles") if isinstance(item.get("socialProfiles"), Mapping) else {}
    socials = [url for key in SOCIAL_KEYS for url in _str_list(socials_by_kind.get(key))]
    reviews = item.get("reviewCount")
    return Place(
        name=name,
        categories=_str_list(item.get("categories")),
        primary_type=_str(item.get("primaryType")),
        place_types=_str_list(item.get("placeTypes")),
        address=_str(item.get("formattedAddress")) or _str(item.get("shortAddress")),
        street=_str(item.get("street")),
        city=_str(item.get("city")),
        postal_code=_str(item.get("postalCode")),
        state=_str(item.get("state")),
        country_code=(_str(item.get("countryCode")) or "").upper() or None,
        lat=_float(item.get("latitude")),
        lng=_float(item.get("longitude")),
        phone=phones[0] if phones else None,
        phones=list(dict.fromkeys(phones)),
        website=_str(item.get("website")),
        website_domain=_str(item.get("websiteDomain")),
        place_id=_str(item.get("placeId")),
        cid=_str(item.get("cid")),
        data_id=_str(item.get("dataId")),
        google_maps_url=_str(item.get("googleMapsUri")),
        emails=_str_list(item.get("emails")),
        socials=list(dict.fromkeys(socials)),
        contacts_status=_str(item.get("contactsStatus")),
        rating=_float(item.get("rating")),
        reviews_count=int(reviews) if isinstance(reviews, int | float) else None,
        business_status=_str(item.get("businessStatus")),
        matched_query=_str(item.get("matchedQuery")),
        description=_str(item.get("description")) or _str(item.get("subtitle")),
        is_chain=item.get("isChain") if isinstance(item.get("isChain"), bool) else None,
        parent_place_id=_str(item.get("parentPlaceId")),
        raw={k: item[k] for k in RAW_FIELDS if k in item},
    )


def map_kaix_items(items: Iterable[Any]) -> list[Place]:
    """Map dataset items, skipping non-objects and untitled rows; first occurrence of a place wins."""
    out: list[Place] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, Mapping):
            continue
        place = map_kaix_item(item)
        if place is None:
            continue
        key = place.place_id or place.cid or f"{place.name}|{place.lat}|{place.lng}"
        if key in seen:
            continue
        seen.add(key)
        out.append(place)
    return out


async def run_payload(apify: ApifyActorAdapter, run_id: str) -> Mapping[str, Any] | None:
    """The raw run object (for ``chargedEventCounts``); None when it cannot be read.

    ApifyRun keeps only id/status/dataset/usage, so this re-reads the run with the generic
    adapter's client and credentials.
    """
    try:
        resp = await send(
            apify._client,  # same package; ApifyRun drops chargedEventCounts
            "GET",
            f"{apify._base}/actor-runs/{run_id}",
            provider=apify.provider,
            headers=apify._headers,
        )
        data = json_body(resp, provider=apify.provider)
    except Exception:  # cost reporting must never fail a paid, finished run
        return None
    if not isinstance(data, Mapping):
        return None
    inner = data.get("data", data)
    return inner if isinstance(inner, Mapping) else None


def ppe_cost(
    run: ApifyRun,
    payload: Mapping[str, Any] | None,
    *,
    event: str,
    items: int,
    price_per_item: float,
    fallback_usd: float,
) -> float:
    """Run cost for a pay-per-event actor: ``usageTotalUsd`` plus the result events not charged yet.

    Apify accounts dataset-item events with a lag, so a just-finished run can report only the start
    event and compute. Without any usage figure the route estimate (``fallback_usd``) is used.
    """
    usage = run.usage_usd
    charged = 0
    if payload is not None:
        if isinstance(payload.get("usageTotalUsd"), int | float):
            usage = max(float(payload["usageTotalUsd"]), usage or 0.0)
        counts = payload.get("chargedEventCounts")
        if isinstance(counts, Mapping) and isinstance(counts.get(event), int | float):
            charged = int(counts[event])
    if usage is None:
        return fallback_usd
    return usage + max(items - charged, 0) * price_per_item


class KaixMapsAdapter:
    """Capability.DISCOVERY adapter; request = MapsSearchRequest, value = list[Place].

    Route params: actor_id, price_per_place (default 0.00008), compute_per_place (0.0001),
    price_per_run (start + fixed compute, 0.002), cap_factor (maxTotalChargeUsd = estimate x factor
    when neither the request nor max_total_charge_usd sets it; 1.5), memory_mb, timeout_s.
    """

    name = "kaix_maps"
    provider = "apify"
    version = "1"
    capability = Capability.DISCOVERY

    def __init__(self, apify: ApifyActorAdapter, *, actor_id: str = KAIX_ACTOR) -> None:
        self._apify = apify
        self._actor_id = actor_id

    @staticmethod
    def _prices(params: Mapping[str, Any]) -> tuple[float, float, float]:
        return (
            float(params.get("price_per_place", PRICE_PER_PLACE)),
            float(params.get("compute_per_place", COMPUTE_PER_PLACE)),
            float(params.get("price_per_run", 0.002)),
        )

    def estimate(self, request: MapsSearchRequest, params: Mapping[str, Any]) -> float:
        per_place, compute, per_run = self._prices(params)
        return per_run + request.max_results * (per_place + compute)

    def charge_cap(self, request: MapsSearchRequest, params: Mapping[str, Any]) -> float:
        """maxTotalChargeUsd for the run: the request's, else the route's, else estimate x cap_factor."""
        if request.max_charge_usd:
            return float(request.max_charge_usd)
        if params.get("max_total_charge_usd"):
            return float(params["max_total_charge_usd"])
        return self.estimate(request, params) * float(params.get("cap_factor", 1.5))

    async def call(self, request: MapsSearchRequest, params: Mapping[str, Any]) -> AdapterResponse:
        actor = actor_path(str(params.get("actor_id", self._actor_id)))
        items, run = await self._apify.run_actor(
            actor, kaix_input(request), max_total_charge_usd=self.charge_cap(request, params), params=params
        )
        places = map_kaix_items(items)
        per_place, compute, per_run = self._prices(params)
        payload = await run_payload(self._apify, run.run_id)
        cost = ppe_cost(
            run,
            payload,
            event=PLACE_EVENT,
            items=len(items),
            price_per_item=per_place,
            fallback_usd=per_run + len(items) * (per_place + compute),
        )
        return AdapterResponse(places, cost, len(places), "places", run.run_id)

    def from_cache(self, data: Any, request: MapsSearchRequest) -> list[Place]:
        return [Place.model_validate(row) for row in data]
