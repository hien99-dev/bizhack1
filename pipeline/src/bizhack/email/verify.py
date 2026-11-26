"""Email verification: the EmailVerifier protocol, the Reoon adapter and the free-mail policy.

ASSUMPTION (Reoon status mapping; check against https://www.reoon.com/articles/api-documentation-
of-reoon-email-verifier/ before relying on edge cases):
    safe -> valid                    role_account -> valid, is_role=True (catch_all if is_catch_all)
    invalid, disabled, spamtrap -> invalid
    catch_all -> catch_all           disposable -> disposable
    unknown, inbox_full -> unknown   anything else -> unknown
A body with status 'error' (bad key, no credits) raises PermanentError.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Literal, Protocol, runtime_checkable

import httpx
from pydantic import BaseModel, ConfigDict

from bizhack.email.address import split_email
from bizhack.email.lexicons import is_freemail_domain
from bizhack.gateway.adapters.base import AdapterResponse, json_body, send
from bizhack.gateway.types import Capability, PermanentError

VerifyStatus = Literal[
    "valid", "invalid", "catch_all", "unknown", "disposable", "freemail_published", "not_checked"
]

REOON_URL = "https://emailverifier.reoon.com/api/v1/verify"

REOON_STATUS_MAP: dict[str, VerifyStatus] = {
    "safe": "valid",
    "valid": "valid",
    "role_account": "valid",
    "invalid": "invalid",
    "disabled": "invalid",
    "spamtrap": "invalid",
    "catch_all": "catch_all",
    "disposable": "disposable",
    "unknown": "unknown",
    "inbox_full": "unknown",
}


class VerifyRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    email: str


class VerifyResult(BaseModel):
    """Outcome of one check; `raw` keeps the provider payload for audit."""

    email: str
    status: VerifyStatus
    is_role: bool = False
    verifier: str
    raw: dict[str, Any] | None = None


@runtime_checkable
class EmailVerifier(Protocol):
    name: str

    async def verify(self, email: str) -> VerifyResult: ...


def map_reoon(email: str, data: Mapping[str, Any]) -> VerifyResult:
    """Map a Reoon verify response onto VerifyResult (see the module docstring for the table)."""
    raw_status = str(data.get("status") or "").strip().lower()
    if raw_status == "error":
        raise PermanentError(f"reoon: {data.get('reason') or 'error'}", cost_usd=0.0)
    status = REOON_STATUS_MAP.get(raw_status, "unknown")
    is_role = raw_status == "role_account" or bool(data.get("is_role_account"))
    if raw_status == "role_account" and data.get("is_catch_all") is True:
        status = "catch_all"
    return VerifyResult(email=email, status=status, is_role=is_role, verifier="reoon", raw=dict(data))


class ReoonVerifier:
    """GET emailverifier.reoon.com/api/v1/verify?email=&key=&mode=power.

    Usable directly (``await verify(email)``) or as a gateway adapter for Capability.EMAIL_VERIFY
    with a VerifyRequest. Route params: price_per_1k (USD per 1k checks, default 1.0).
    Transport/HTTP failures raise the gateway's TransientError/PermanentError.
    """

    name = "reoon"
    provider = "reoon"
    version = "1"
    capability = Capability.EMAIL_VERIFY

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        *,
        mode: Literal["power", "quick"] = "power",
        url: str = REOON_URL,
        timeout_s: float = 60.0,
    ) -> None:
        self._client = client
        self._key = api_key
        self._mode = mode
        self._url = url
        self._timeout = timeout_s

    async def verify(self, email: str) -> VerifyResult:
        params = {"email": email, "key": self._key, "mode": self._mode}
        resp = await send(
            self._client, "GET", self._url, provider=self.provider, params=params, timeout=self._timeout
        )
        data = json_body(resp, provider=self.provider)
        if not isinstance(data, Mapping):
            raise PermanentError("reoon: unexpected response body", cost_usd=0.0)
        return map_reoon(email, data)

    def estimate(self, request: VerifyRequest, params: Mapping[str, Any]) -> float:
        return float(params.get("price_per_1k", 1.0)) / 1000

    async def call(self, request: VerifyRequest, params: Mapping[str, Any]) -> AdapterResponse:
        result = await self.verify(request.email)
        return AdapterResponse(result, self.estimate(request, params), 1.0, "checks")

    def from_cache(self, data: Any, request: VerifyRequest) -> VerifyResult:
        return VerifyResult.model_validate(data)


class FreemailPolicy:
    """Wraps a verifier: free-mail is never SMTP-checked (unreliable) and gets 'freemail_published'.

    Only use it for addresses the org published itself; derived free-mail addresses are never built.
    """

    name = "freemail_policy"

    def __init__(self, inner: EmailVerifier, *, is_freemail: Callable[[str], bool] = is_freemail_domain):
        self._inner = inner
        self._is_freemail = is_freemail

    def should_verify(self, email: str) -> bool:
        return not self._is_freemail(split_email(email)[1])

    async def verify(self, email: str) -> VerifyResult:
        if not self.should_verify(email):
            return VerifyResult(email=email, status="freemail_published", verifier=self.name)
        return await self._inner.verify(email)
