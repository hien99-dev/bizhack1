"""Adapter protocol plus shared HTTP helpers that map failures onto the error taxonomy."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, NamedTuple, Protocol, runtime_checkable

import httpx

from bizhack.gateway.types import Capability, GatewayError, PermanentError, TransientError

_TRANSIENT_STATUS = frozenset({408, 425, 429})


class AdapterResponse(NamedTuple):
    """What ``Adapter.call`` returns (a plain 5-tuple is accepted too)."""

    value: Any
    cost_usd: float | None
    units: float
    unit_type: str
    external_run_id: str | None = None


@runtime_checkable
class Adapter(Protocol):
    """A provider adapter. ``name`` is what routes reference; ``provider`` is the billing vendor.

    Optional hook: ``from_cache(data, request)`` rebuilds a typed value from cached JSON.
    """

    name: str
    version: str
    provider: str
    capability: Capability | None

    async def call(self, request: Any, params: Mapping[str, Any]) -> AdapterResponse: ...

    def estimate(self, request: Any, params: Mapping[str, Any]) -> float: ...


def parse_retry_after(value: str | None) -> float | None:
    """Retry-After as seconds (accepts delta-seconds or an HTTP date)."""
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


def error_for_status(
    status: int, message: str, *, retry_after: float | None = None, cost_usd: float | None = 0.0
) -> GatewayError:
    """429/408/425/5xx -> TransientError, other 4xx -> PermanentError."""
    if status in _TRANSIENT_STATUS or status >= 500:
        return TransientError(message, retry_after=retry_after, status_code=status, cost_usd=cost_usd)
    return PermanentError(message, status_code=status, cost_usd=cost_usd)


async def send(
    client: httpx.AsyncClient, method: str, url: str, *, provider: str, **kwargs: Any
) -> httpx.Response:
    """Issue a request; raise mapped gateway errors for transport failures and HTTP >= 400."""
    try:
        resp = await client.request(method, url, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise TransientError(f"{provider}: connect failed ({type(exc).__name__})", cost_usd=0.0) from exc
    except httpx.TimeoutException as exc:
        # The provider may have processed (and billed) the request: cost unknown.
        raise TransientError(f"{provider}: timeout ({type(exc).__name__})") from exc
    except httpx.TransportError as exc:
        raise TransientError(f"{provider}: transport error ({type(exc).__name__})") from exc
    if resp.status_code >= 400:
        raise error_for_status(
            resp.status_code,
            f"{provider}: HTTP {resp.status_code}: {resp.text[:300]}",
            retry_after=parse_retry_after(resp.headers.get("Retry-After")),
        )
    return resp


def json_body(resp: httpx.Response, *, provider: str) -> Any:
    try:
        return resp.json()
    except ValueError as exc:
        raise TransientError(f"{provider}: invalid JSON body", cost_usd=None) from exc
