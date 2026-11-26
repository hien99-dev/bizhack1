"""Reoon verifier (respx-mocked HTTP), status mapping, gateway integration and free-mail policy."""

from __future__ import annotations

import httpx
import pytest
import respx

from bizhack.email.verify import (
    REOON_URL,
    EmailVerifier,
    FreemailPolicy,
    ReoonVerifier,
    VerifyRequest,
    VerifyResult,
    map_reoon,
)
from bizhack.gateway import Capability, Gateway, InMemoryCache, InMemoryLedger, RouteTable
from bizhack.gateway.types import PermanentError, TransientError


class NoSleep:
    async def __call__(self, seconds: float) -> None:
        return None


@pytest.fixture
async def client():
    async with httpx.AsyncClient() as c:
        yield c


def reoon_body(status: str, **extra) -> dict:
    return {"email": "ivana.horvat@muzej.hr", "status": status, "overall_score": 90, **extra}


async def test_reoon_request_and_safe_mapping(client):
    verifier = ReoonVerifier(client, "secret-key")
    with respx.mock() as mock:
        route = mock.get(REOON_URL).mock(return_value=httpx.Response(200, json=reoon_body("safe")))
        result = await verifier.verify("ivana.horvat@muzej.hr")
    params = route.calls.last.request.url.params
    assert (params["email"], params["key"], params["mode"]) == (
        "ivana.horvat@muzej.hr",
        "secret-key",
        "power",
    )
    assert (result.status, result.is_role, result.verifier) == ("valid", False, "reoon")
    assert result.raw["overall_score"] == 90
    assert isinstance(verifier, EmailVerifier)


@pytest.mark.parametrize(
    ("reoon_status", "extra", "status", "is_role"),
    [
        ("safe", {}, "valid", False),
        ("invalid", {}, "invalid", False),
        ("disabled", {}, "invalid", False),
        ("spamtrap", {}, "invalid", False),
        ("catch_all", {}, "catch_all", False),
        ("unknown", {}, "unknown", False),
        ("inbox_full", {}, "unknown", False),
        ("disposable", {}, "disposable", False),
        ("role_account", {}, "valid", True),
        ("role_account", {"is_catch_all": True}, "catch_all", True),
        ("safe", {"is_role_account": True}, "valid", True),
        ("SAFE", {}, "valid", False),
        ("something_new", {}, "unknown", False),
        ("", {}, "unknown", False),
    ],
)
def test_map_reoon(reoon_status, extra, status, is_role):
    result = map_reoon("x@muzej.hr", reoon_body(reoon_status, **extra))
    assert (result.status, result.is_role) == (status, is_role)


async def test_reoon_error_body_is_permanent(client):
    verifier = ReoonVerifier(client, "bad-key")
    with respx.mock() as mock:
        mock.get(REOON_URL).mock(
            return_value=httpx.Response(200, json={"status": "error", "reason": "Invalid API key"})
        )
        with pytest.raises(PermanentError, match="Invalid API key"):
            await verifier.verify("x@muzej.hr")


@pytest.mark.parametrize(
    ("code", "exc"), [(429, TransientError), (503, TransientError), (401, PermanentError)]
)
async def test_reoon_http_errors(client, code, exc):
    verifier = ReoonVerifier(client, "k")
    with respx.mock() as mock:
        mock.get(REOON_URL).mock(return_value=httpx.Response(code, text="nope"))
        with pytest.raises(exc):
            await verifier.verify("x@muzej.hr")


async def test_reoon_quick_mode_and_estimate(client):
    verifier = ReoonVerifier(client, "k", mode="quick")
    with respx.mock() as mock:
        route = mock.get(REOON_URL).mock(return_value=httpx.Response(200, json=reoon_body("valid")))
        resp = await verifier.call(VerifyRequest(email="x@muzej.hr"), {"price_per_1k": 2.0})
    assert route.calls.last.request.url.params["mode"] == "quick"
    assert resp.value.status == "valid"
    assert (resp.cost_usd, resp.units, resp.unit_type) == (0.002, 1.0, "checks")
    assert verifier.estimate(VerifyRequest(email="x@muzej.hr"), {}) == 0.001


async def test_reoon_through_gateway_with_cache(client):
    routes = RouteTable.from_dict(
        {"email_verify": {"verify": [{"adapter": "reoon", "params": {"price_per_1k": 1.0}}]}}
    )
    ledger = InMemoryLedger()
    gw = Gateway(
        routes, {"reoon": ReoonVerifier(client, "k")}, ledger, cache=InMemoryCache(), sleep=NoSleep()
    )
    req = VerifyRequest(email="ivana.horvat@muzej.hr")
    with respx.mock() as mock:
        route = mock.get(REOON_URL).mock(return_value=httpx.Response(200, json=reoon_body("catch_all")))
        first = await gw.run(Capability.EMAIL_VERIFY, "verify", req, cache_ttl=30 * 86400)
        second = await gw.run(Capability.EMAIL_VERIFY, "verify", req, cache_ttl=30 * 86400)
    assert route.call_count == 1
    assert isinstance(second.value, VerifyResult)
    assert first.value.status == second.value.status == "catch_all"
    assert (first.cache_hit, second.cache_hit) == (False, True)
    assert [r.provider for r in ledger.records] == ["reoon", "reoon"]


class RecordingVerifier:
    name = "fake"

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def verify(self, email: str) -> VerifyResult:
        self.seen.append(email)
        return VerifyResult(email=email, status="valid", verifier=self.name)


async def test_freemail_policy_skips_freemail():
    inner = RecordingVerifier()
    policy = FreemailPolicy(inner)
    free = await policy.verify("udruga.sport@gmail.com")
    isp = await policy.verify("ivana.horvat@zg.t-com.hr")
    work = await policy.verify("ivana.horvat@muzej.hr")
    assert (free.status, free.verifier) == ("freemail_published", "freemail_policy")
    assert isp.status == "freemail_published"
    assert work.status == "valid"
    assert inner.seen == ["ivana.horvat@muzej.hr"]
    assert policy.should_verify("info@muzej.hr") and not policy.should_verify("x@gmx.de")
    assert isinstance(policy, EmailVerifier)
