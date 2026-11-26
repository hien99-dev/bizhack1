"""Apify actor adapter: run lifecycle (start -> poll -> dataset), failures and resume."""

from __future__ import annotations

import json
from uuid import uuid4

import httpx
import pytest
import respx

from bizhack.gateway import CallContext, Capability, Gateway, InMemoryLedger, NoRouteAvailable, RouteTable
from bizhack.gateway.adapters import ApifyActorAdapter, ApifyRun
from bizhack.gateway.types import PermanentError, TransientError

API = "https://api.apify.com/v2"
ACTOR = "harvestapi/linkedin-profile-search-by-name"
RUNS_URL = f"{API}/acts/harvestapi~linkedin-profile-search-by-name/runs"
ROUTES = RouteTable.from_dict(
    {
        "linkedin": {
            "apify": [
                {
                    "adapter": "apify_actor",
                    "params": {
                        "actor_id": ACTOR,
                        "price_per_run": 0.004,
                        "price_per_item": 0.002,
                        "est_items": 3,
                        "max_items": 5,
                        "max_total_charge_usd": 0.05,
                    },
                }
            ]
        }
    }
)


def run_payload(run_id: str, status: str, usage: float | None = 0.0, dataset: str | None = "ds1") -> dict:
    return {"data": {"id": run_id, "status": status, "defaultDatasetId": dataset, "usageTotalUsd": usage}}


class Sleeps(list):
    async def __call__(self, seconds: float) -> None:
        self.append(seconds)


@pytest.fixture
async def client():
    async with httpx.AsyncClient() as c:
        yield c


async def test_run_lifecycle_with_polling_through_gateway(client):
    sleeps, started = Sleeps(), []

    async def on_started(run: ApifyRun) -> None:
        started.append(run.run_id)

    adapter = ApifyActorAdapter(
        client, "apify-token", sleep=sleeps, poll_interval_s=2.0, on_run_started=on_started
    )
    ledger = InMemoryLedger()
    gw = Gateway(ROUTES, {adapter.name: adapter}, ledger, sleep=sleeps)
    run_input = {"firstName": "Ana", "lastName": "Horvat", "company": "Muzej grada Zagreba"}
    ctx = CallContext(campaign_id=uuid4(), stage="S9")

    with respx.mock() as mock:
        start = mock.post(RUNS_URL).mock(
            return_value=httpx.Response(201, json=run_payload("run1", "RUNNING"))
        )
        poll = mock.get(f"{API}/actor-runs/run1").mock(
            side_effect=[
                httpx.Response(200, json=run_payload("run1", "RUNNING")),
                httpx.Response(502),  # transient poll error is tolerated, never re-runs the actor
                httpx.Response(200, json=run_payload("run1", "SUCCEEDED", usage=0.0123)),
            ]
        )
        items = mock.get(f"{API}/datasets/ds1/items").mock(
            return_value=httpx.Response(
                200, json=[{"fullName": "Ana Horvat"}, {"fullName": "Ana Horvat-Kos"}]
            )
        )
        result = await gw.run(Capability.LINKEDIN, "apify", run_input, ctx)

    assert result.value == [{"fullName": "Ana Horvat"}, {"fullName": "Ana Horvat-Kos"}]
    assert result.cost_usd == pytest.approx(0.0123)
    assert result.external_run_id == "run1" and started == ["run1"]

    sent = start.calls.last.request
    assert sent.headers["Authorization"] == "Bearer apify-token"
    assert "apify-token" not in str(sent.url)
    assert sent.url.params["waitForFinish"] == "60"
    assert sent.url.params["maxTotalChargeUsd"] == "0.0500"
    assert sent.url.params["maxItems"] == "5"
    assert json.loads(sent.content) == run_input
    assert start.call_count == 1 and poll.call_count == 3
    assert sleeps == [2.0, 2.0, 2.0]
    assert items.calls.last.request.url.params["clean"] == "true"
    assert items.calls.last.request.url.params["format"] == "json"

    [rec] = ledger.records
    assert (rec.status, rec.provider, rec.external_run_id) == ("ok", "apify", "run1")
    assert rec.adapter == f"apify_actor:{ACTOR}"
    assert (rec.units, rec.unit_type) == (2, "items")
    assert rec.actual_usd == pytest.approx(0.0123) and rec.est_usd == pytest.approx(0.01)
    assert rec.stage == "S9"


async def test_finished_within_wait_for_finish_needs_no_polling(client):
    sleeps = Sleeps()
    adapter = ApifyActorAdapter(client, "t", sleep=sleeps)
    with respx.mock() as mock:
        mock.post(RUNS_URL).mock(
            return_value=httpx.Response(201, json=run_payload("r", "SUCCEEDED", usage=None))
        )
        mock.get(f"{API}/datasets/ds1/items").mock(return_value=httpx.Response(200, json=[{"a": 1}]))
        resp = await adapter.call({}, {"actor_id": ACTOR, "price_per_run": 0.004, "price_per_item": 0.002})
    assert sleeps == []
    assert resp.value == [{"a": 1}] and resp.external_run_id == "r"
    assert resp.cost_usd == pytest.approx(0.006)  # no usageTotalUsd -> route prices x items


async def test_failed_run_is_permanent_and_not_rerun(client):
    adapter = ApifyActorAdapter(client, "t", sleep=Sleeps())
    ledger = InMemoryLedger()
    gw = Gateway(ROUTES, {adapter.name: adapter}, ledger, sleep=Sleeps())
    with respx.mock() as mock:
        start = mock.post(RUNS_URL).mock(
            return_value=httpx.Response(201, json=run_payload("run2", "RUNNING"))
        )
        mock.get(f"{API}/actor-runs/run2").mock(
            return_value=httpx.Response(200, json=run_payload("run2", "FAILED", usage=0.02))
        )
        with pytest.raises(NoRouteAvailable) as info:
            await gw.run(Capability.LINKEDIN, "apify", {"firstName": "Ana"})
    assert start.call_count == 1
    assert isinstance(info.value.__cause__, PermanentError)
    [rec] = ledger.records
    assert (rec.status, rec.external_run_id, rec.actual_usd) == ("error", "run2", 0.02)


async def test_polling_is_bounded(client):
    sleeps = Sleeps()
    adapter = ApifyActorAdapter(client, "t", sleep=sleeps, max_polls=2, poll_interval_s=1.0)
    with respx.mock() as mock:
        mock.post(RUNS_URL).mock(return_value=httpx.Response(201, json=run_payload("r3", "READY")))
        mock.get(f"{API}/actor-runs/r3").mock(
            return_value=httpx.Response(200, json=run_payload("r3", "RUNNING"))
        )
        with pytest.raises(PermanentError) as info:
            await adapter.call({}, {"actor_id": ACTOR})
    assert info.value.external_run_id == "r3"
    assert sleeps == [1.0, 1.0]


async def test_start_429_is_transient_and_collect_resumes_existing_run(client):
    adapter = ApifyActorAdapter(client, "t", sleep=Sleeps())
    with respx.mock() as mock:
        mock.post(RUNS_URL).mock(return_value=httpx.Response(429, headers={"Retry-After": "3"}))
        mock.get(f"{API}/actor-runs/old").mock(
            return_value=httpx.Response(200, json=run_payload("old", "SUCCEEDED", usage=0.5, dataset="dsx"))
        )
        mock.get(f"{API}/datasets/dsx/items").mock(return_value=httpx.Response(200, json=[1, 2, 3]))
        with pytest.raises(TransientError) as info:
            await adapter.call({}, {"actor_id": ACTOR})
        assert info.value.retry_after == 3.0
        items, run = await adapter.collect("old")
    assert items == [1, 2, 3] and run.usage_usd == 0.5
