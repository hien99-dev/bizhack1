"""Generic Apify actor adapter: start run -> poll until terminal -> fetch dataset items."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from bizhack.gateway.adapters.base import AdapterResponse, json_body, send
from bizhack.gateway.types import Capability, PermanentError, TransientError

APIFY_BASE_URL = "https://api.apify.com/v2"
TERMINAL_STATUSES = frozenset({"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"})

type Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class ApifyRun:
    run_id: str
    status: str
    dataset_id: str | None
    usage_usd: float | None

    @classmethod
    def from_api(cls, payload: Mapping[str, Any]) -> ApifyRun:
        data = payload.get("data", payload)
        usage = data.get("usageTotalUsd")
        return cls(
            run_id=str(data["id"]),
            status=str(data.get("status", "")),
            dataset_id=data.get("defaultDatasetId"),
            usage_usd=float(usage) if usage is not None else None,
        )

    @property
    def finished(self) -> bool:
        return self.status in TERMINAL_STATUSES


def actor_path(actor_id: str) -> str:
    """Apify URLs use ``owner~name`` instead of ``owner/name``."""
    return actor_id.replace("/", "~")


class ApifyActorAdapter:
    """Request = actor input (a mapping). Route params: actor_id (required),
    max_total_charge_usd, max_items, timeout_s, memory_mb, and either est_usd or
    price_per_run + price_per_item x est_items for estimates.

    Once a run has started, failures never trigger a re-run of the same actor
    (that would pay twice): they raise ``PermanentError`` carrying the run id.
    """

    name = "apify_actor"
    provider = "apify"
    version = "1"
    capability: Capability | None = None

    def __init__(
        self,
        client: httpx.AsyncClient,
        token: str,
        *,
        base_url: str = APIFY_BASE_URL,
        wait_for_finish_s: int = 60,
        poll_interval_s: float = 5.0,
        max_polls: int = 120,
        sleep: Sleep = asyncio.sleep,
        on_run_started: Callable[[ApifyRun], Awaitable[None]] | None = None,
    ) -> None:
        self._client = client
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}
        self.wait_for_finish_s = wait_for_finish_s
        self.poll_interval_s = poll_interval_s
        self.max_polls = max_polls
        self._sleep = sleep
        self._on_run_started = on_run_started

    def estimate(self, request: Any, params: Mapping[str, Any]) -> float:
        if "est_usd" in params:
            return float(params["est_usd"])
        per_run = float(params.get("price_per_run", 0))
        return per_run + float(params.get("price_per_item", 0)) * float(params.get("est_items", 0))

    async def call(self, request: Mapping[str, Any], params: Mapping[str, Any]) -> AdapterResponse:
        cap = params.get("max_total_charge_usd") or self.estimate(request, params) or None
        items, run = await self.run_actor(
            params["actor_id"], dict(request), max_total_charge_usd=cap, params=params
        )
        return AdapterResponse(items, _cost(run, items, params), len(items), "items", run.run_id)

    async def run_actor(
        self,
        actor_id: str,
        run_input: Mapping[str, Any],
        *,
        max_total_charge_usd: float | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> tuple[list[Any], ApifyRun]:
        run = await self.start_run(
            actor_id, run_input, max_total_charge_usd=max_total_charge_usd, params=params
        )
        return await self.collect(run)

    async def start_run(
        self,
        actor_id: str,
        run_input: Mapping[str, Any],
        *,
        max_total_charge_usd: float | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> ApifyRun:
        params = params or {}
        query: dict[str, str | int] = {"waitForFinish": self.wait_for_finish_s}
        if max_total_charge_usd:
            query["maxTotalChargeUsd"] = f"{float(max_total_charge_usd):.4f}"
        for key, api_key in (("max_items", "maxItems"), ("timeout_s", "timeout"), ("memory_mb", "memory")):
            if params.get(key) is not None:
                query[api_key] = int(params[key])
        resp = await send(
            self._client,
            "POST",
            f"{self._base}/acts/{actor_path(actor_id)}/runs",
            provider=self.provider,
            params=query,
            json=dict(run_input),
            headers=self._headers,
        )
        run = ApifyRun.from_api(json_body(resp, provider=self.provider))
        if self._on_run_started is not None:
            await self._on_run_started(run)
        return run

    async def collect(self, run: ApifyRun | str) -> tuple[list[Any], ApifyRun]:
        """Wait for a (possibly previously started) run and return its dataset items."""
        if isinstance(run, str):
            run = await self.get_run(run)
        run = await self.wait_for_run(run)
        if run.status != "SUCCEEDED":
            raise PermanentError(
                f"apify run {run.run_id} ended {run.status}",
                cost_usd=run.usage_usd,
                external_run_id=run.run_id,
            )
        if not run.dataset_id:
            return [], run
        return await self.fetch_items(run), run

    async def get_run(self, run_id: str) -> ApifyRun:
        resp = await send(
            self._client,
            "GET",
            f"{self._base}/actor-runs/{run_id}",
            provider=self.provider,
            headers=self._headers,
        )
        return ApifyRun.from_api(json_body(resp, provider=self.provider))

    async def wait_for_run(self, run: ApifyRun) -> ApifyRun:
        """Poll (bounded) until terminal; transient poll errors are tolerated."""
        polls = 0
        while not run.finished:
            if polls >= self.max_polls:
                raise PermanentError(
                    f"apify run {run.run_id} still {run.status} after {polls} polls",
                    cost_usd=run.usage_usd,
                    external_run_id=run.run_id,
                )
            await self._sleep(self.poll_interval_s)
            polls += 1
            try:
                run = await self.get_run(run.run_id)
            except TransientError:
                continue
        return run

    async def fetch_items(self, run: ApifyRun, *, attempts: int = 3) -> list[Any]:
        url = f"{self._base}/datasets/{run.dataset_id}/items"
        for attempt in range(1, attempts + 1):
            try:
                resp = await send(
                    self._client,
                    "GET",
                    url,
                    provider=self.provider,
                    params={"clean": "true", "format": "json"},
                    headers=self._headers,
                )
                items = json_body(resp, provider=self.provider)
                break
            except TransientError as exc:
                if attempt == attempts:
                    raise PermanentError(
                        f"apify dataset fetch failed for run {run.run_id}: {exc}",
                        cost_usd=run.usage_usd,
                        external_run_id=run.run_id,
                    ) from exc
                await self._sleep(self.poll_interval_s)
        if not isinstance(items, list):
            raise PermanentError(
                f"apify dataset {run.dataset_id}: expected a list",
                cost_usd=run.usage_usd,
                external_run_id=run.run_id,
            )
        return items


def _cost(run: ApifyRun, items: list[Any], params: Mapping[str, Any]) -> float | None:
    """run.usageTotalUsd when present, else route prices x items (None if unpriced)."""
    if run.usage_usd is not None:
        return run.usage_usd
    if "price_per_item" in params or "price_per_run" in params:
        return float(params.get("price_per_run", 0)) + float(params.get("price_per_item", 0)) * len(items)
    return None
