"""SERP capability: request/result models, Serper.dev and the Apify scraperlink actor."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

from bizhack.gateway.adapters.apify import ApifyActorAdapter
from bizhack.gateway.adapters.base import AdapterResponse, json_body, send
from bizhack.gateway.types import Capability

SERPER_URL = "https://google.serper.dev/search"
SCRAPERLINK_ACTOR = "scraperlink~google-search-results-serp-scraper"


class SerpRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    query: str
    gl: str | None = None  # country, e.g. "rs", "hr", "me"
    hl: str | None = None  # UI language, e.g. "sr", "hr"
    num: int = Field(default=10, ge=1, le=100)

    @property
    def pages(self) -> int:
        return math.ceil(self.num / 10)


class SerpResult(BaseModel):
    title: str
    link: str
    snippet: str | None = None
    position: int


def _results_from_cache(data: Any) -> list[SerpResult]:
    return [SerpResult.model_validate(row) for row in data]


def _map_rows(rows: Iterable[Mapping[str, Any]], limit: int | None = None) -> list[SerpResult]:
    """Map organic rows (title/link|url/snippet|description/position|rank) onto SerpResult."""
    out: list[SerpResult] = []
    for row in rows:
        link = row.get("link") or row.get("url")
        if not link:
            continue
        position = row.get("position") or row.get("rank") or len(out) + 1
        out.append(
            SerpResult(
                title=str(row.get("title") or ""),
                link=str(link),
                snippet=row.get("snippet") or row.get("description"),
                position=int(position),
            )
        )
    return out[:limit] if limit else out


class SerperAdapter:
    """POST google.serper.dev/search. Route params: price_per_1k (USD per 1k credits)."""

    name = "serper"
    provider = "serper"
    version = "1"
    capability = Capability.SERP

    def __init__(self, client: httpx.AsyncClient, api_key: str, *, url: str = SERPER_URL) -> None:
        self._client = client
        self._url = url
        self._headers = {"X-API-KEY": api_key}

    def estimate(self, request: SerpRequest, params: Mapping[str, Any]) -> float:
        credits = 1 if request.num <= 10 else 2
        return credits * float(params.get("price_per_1k", 1.0)) / 1000

    async def call(self, request: SerpRequest, params: Mapping[str, Any]) -> AdapterResponse:
        body: dict[str, Any] = {"q": request.query, "num": request.num}
        if request.gl:
            body["gl"] = request.gl
        if request.hl:
            body["hl"] = request.hl
        resp = await send(
            self._client, "POST", self._url, provider=self.provider, json=body, headers=self._headers
        )
        data = json_body(resp, provider=self.provider)
        credits = float(data.get("credits") or 1)
        results = _map_rows(data.get("organic") or [])
        return AdapterResponse(
            results, credits * float(params.get("price_per_1k", 1.0)) / 1000, credits, "credits"
        )

    def from_cache(self, data: Any, request: SerpRequest) -> list[SerpResult]:
        return _results_from_cache(data)


# --- Apify scraperlink actor -------------------------------------------------------------
# ASSUMPTION: the actor's input/output schemas were not verified against the live actor.
# Input keys below follow its public docs as summarised in research (keyword, country,
# language, limit; limit MUST be set or it bills every page). Output rows are accepted
# either flat or nested under organic_results/organicResults/organic/results. Adjust only
# these two functions if the actor differs.


def scraperlink_input(request: SerpRequest) -> dict[str, Any]:
    """Actor input for one query."""
    run_input: dict[str, Any] = {"keyword": request.query, "limit": str(request.num)}
    if request.gl:
        run_input["country"] = request.gl
    if request.hl:
        run_input["language"] = request.hl
    return run_input


_NESTED_KEYS = ("organic_results", "organicResults", "organic", "results")


def map_scraperlink_items(items: Iterable[Any], *, limit: int | None = None) -> list[SerpResult]:
    """Flatten actor dataset items into SerpResult rows."""
    rows: list[Mapping[str, Any]] = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        nested = next((item[k] for k in _NESTED_KEYS if isinstance(item.get(k), list)), None)
        rows.extend(r for r in (nested if nested is not None else [item]) if isinstance(r, Mapping))
    return _map_rows(rows, limit)


class ApifyScraperlinkSerp:
    """SERP via the scraperlink Apify actor. Route params: actor_id, price_per_1k (pages),
    max_total_charge_usd."""

    name = "apify_scraperlink_serp"
    provider = "apify"
    version = "1"
    capability = Capability.SERP

    def __init__(self, apify: ApifyActorAdapter, *, actor_id: str = SCRAPERLINK_ACTOR) -> None:
        self._apify = apify
        self._actor_id = actor_id

    def estimate(self, request: SerpRequest, params: Mapping[str, Any]) -> float:
        return request.pages * float(params.get("price_per_1k", 0.5)) / 1000

    async def call(self, request: SerpRequest, params: Mapping[str, Any]) -> AdapterResponse:
        cap = params.get("max_total_charge_usd") or self.estimate(request, params)
        items, run = await self._apify.run_actor(
            params.get("actor_id", self._actor_id),
            scraperlink_input(request),
            max_total_charge_usd=cap,
            params=params,
        )
        cost = run.usage_usd if run.usage_usd is not None else self.estimate(request, params)
        results = map_scraperlink_items(items, limit=request.num)
        return AdapterResponse(results, cost, request.pages, "serp_pages", run.run_id)

    def from_cache(self, data: Any, request: SerpRequest) -> list[SerpResult]:
        return _results_from_cache(data)
