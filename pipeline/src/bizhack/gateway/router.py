"""Gateway.run: route chain -> cache -> estimate -> budget -> call (retries) -> fallback -> ledger."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import structlog
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from bizhack.gateway.adapters.base import Adapter
from bizhack.gateway.budget import BudgetPolicy
from bizhack.gateway.cache import Cache
from bizhack.gateway.circuit import CircuitBreaker
from bizhack.gateway.hashing import cache_key, request_hash, to_jsonable
from bizhack.gateway.ledger import CallStatus, Ledger, ProviderCallRecord
from bizhack.gateway.routes import RouteEntry, RouteTable
from bizhack.gateway.types import (
    BudgetExceeded,
    CallContext,
    CallResult,
    Capability,
    NoRouteAvailable,
    TransientError,
)

__all__ = ["CircuitBreaker", "Gateway"]

log = structlog.get_logger("bizhack.gateway")

type Sleep = Callable[[float], Awaitable[None]]
_MISS = object()


@dataclass(frozen=True, slots=True)
class _Call:
    capability: Capability
    purpose: str
    ctx: CallContext
    request_hash: str


class Gateway:
    """Single entry point for every paid/external call.

    ``cache`` is one cache for all capabilities or a per-capability mapping
    (e.g. ``{Capability.LLM: PostgresCache(db, "llm_cache"), Capability.SERP: ...}``).
    """

    def __init__(
        self,
        routes: RouteTable,
        adapters: Mapping[str, Adapter],
        ledger: Ledger,
        *,
        cache: Cache | Mapping[Capability, Cache] | None = None,
        budget: BudgetPolicy | None = None,
        breaker: CircuitBreaker | None = None,
        max_attempts: int = 4,
        backoff_initial_s: float = 0.5,
        backoff_max_s: float = 20.0,
        max_retry_after_s: float = 60.0,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.routes = routes
        self.adapters = dict(adapters)
        self.ledger = ledger
        self.budget = budget or BudgetPolicy()
        self.breaker = breaker or CircuitBreaker()
        self.max_attempts = max_attempts
        self.max_retry_after_s = max_retry_after_s
        self._cache = cache
        self._sleep = sleep
        self._backoff = wait_exponential_jitter(
            multiplier=backoff_initial_s, max=backoff_max_s, jitter=backoff_initial_s
        )

    async def run(
        self,
        capability: Capability | str,
        purpose: str,
        request: Any,
        ctx: CallContext | None = None,
        *,
        country: str | None = None,
        cache_ttl: float | None = None,
        budget: BudgetPolicy | None = None,
    ) -> CallResult[Any]:
        """Run ``request`` on the best available route.

        ``cache_ttl`` (seconds) enables cache lookup/store; ``None`` disables caching.
        ``budget`` overrides the gateway's default policy for this call (e.g. per campaign).
        Raises ``BudgetExceeded`` (campaign cap, or every route blocked by a provider cap)
        or ``NoRouteAvailable``.
        """
        info = _Call(Capability(capability), purpose, ctx or CallContext(), request_hash(request))
        policy = budget or self.budget
        cache = self._cache_for(info.capability) if cache_ttl else None
        attempts: list[tuple[str, str]] = []
        budget_error: BudgetExceeded | None = None
        last_exc: BaseException | None = None

        for rank, entry in enumerate(self.routes.resolve(info.capability, purpose, country=country)):
            fallback = rank > 0
            adapter = self.adapters.get(entry.adapter)
            if adapter is None:
                attempts.append((entry.key, "adapter not registered"))
                continue
            if self.breaker.is_open(entry.key):
                attempts.append((entry.key, "circuit open"))
                continue

            key = cache_key(entry.adapter, entry.params, request) if cache is not None else ""
            if cache is not None:
                started = time.perf_counter()
                hit = await self._cache_get(cache, key, adapter, request)
                if hit is not _MISS:
                    latency = _ms(started)
                    await self.ledger.record(
                        self._row(
                            info,
                            entry,
                            adapter,
                            "fallback" if fallback else "ok",
                            actual_usd=0.0,
                            cache_hit=True,
                            unit_type="cache",
                            latency_ms=latency,
                        )
                    )
                    log.debug("gateway.cache_hit", route=entry.key, purpose=purpose)
                    return CallResult(
                        value=hit,
                        provider=adapter.provider,
                        adapter=adapter.name,
                        cost_usd=0.0,
                        cache_hit=True,
                        latency_ms=latency,
                        fallback_used=fallback,
                        route_key=entry.key,
                    )

            started = time.perf_counter()
            try:
                est = float(adapter.estimate(request, entry.params))
            except Exception as exc:  # estimate() failed: treat like an adapter error
                last_exc = await self._fail(info, entry, adapter, exc, 0.0, started, attempts)
                continue
            try:  # ledger/DB errors here propagate: never spend without a budget check
                await policy.check(self.ledger, info.ctx, adapter.provider, est)
            except BudgetExceeded as exc:
                await self.ledger.record(
                    self._row(
                        info,
                        entry,
                        adapter,
                        "budget_blocked",
                        est_usd=est,
                        actual_usd=0.0,
                        error_class="BudgetExceeded",
                    )
                )
                log.warning("gateway.budget_blocked", route=entry.key, scope=exc.scope, detail=str(exc))
                if exc.scope == "campaign":
                    raise
                budget_error = exc
                attempts.append((entry.key, str(exc)))
                continue

            try:
                value, actual, units, unit_type, run_id = _unpack(
                    await self._call_with_retries(adapter, request, entry.params)
                )
            except Exception as exc:
                last_exc = await self._fail(info, entry, adapter, exc, est, started, attempts)
                continue

            latency = _ms(started)
            self.breaker.record(entry.key, ok=True)
            await self.ledger.record(
                self._row(
                    info,
                    entry,
                    adapter,
                    "fallback" if fallback else "ok",
                    est_usd=est,
                    actual_usd=actual,
                    units=units,
                    unit_type=unit_type,
                    latency_ms=latency,
                    external_run_id=run_id,
                )
            )
            if cache is not None and value is not None:
                await self._cache_set(cache, key, value, cache_ttl or 0)
            return CallResult(
                value=value,
                provider=adapter.provider,
                adapter=adapter.name,
                cost_usd=actual if actual is not None else est,
                cache_hit=False,
                latency_ms=latency,
                fallback_used=fallback,
                route_key=entry.key,
                external_run_id=run_id,
            )

        if budget_error is not None:
            raise budget_error
        raise NoRouteAvailable(info.capability.value, purpose, attempts) from last_exc

    async def _call_with_retries(self, adapter: Adapter, request: Any, params: Mapping[str, Any]) -> Any:
        retrying = AsyncRetrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=self._wait,
            retry=retry_if_exception_type(TransientError),
            reraise=True,
            sleep=self._sleep,
            before_sleep=_log_retry,
        )
        return await retrying(adapter.call, request, params)

    def _wait(self, state: RetryCallState) -> float:
        exc = state.outcome.exception() if state.outcome else None
        retry_after = getattr(exc, "retry_after", None)
        if retry_after is not None:
            return min(float(retry_after), self.max_retry_after_s)
        return self._backoff(state)

    async def _fail(
        self,
        info: _Call,
        entry: RouteEntry,
        adapter: Adapter,
        exc: Exception,
        est: float,
        started: float,
        attempts: list[tuple[str, str]],
    ) -> Exception:
        self.breaker.record(entry.key, ok=False)
        await self.ledger.record(
            self._row(
                info,
                entry,
                adapter,
                "error",
                est_usd=est,
                actual_usd=getattr(exc, "cost_usd", None),
                latency_ms=_ms(started),
                error_class=type(exc).__name__,
                external_run_id=getattr(exc, "external_run_id", None),
            )
        )
        log.warning("gateway.route_failed", route=entry.key, error=type(exc).__name__, detail=str(exc)[:300])
        attempts.append((entry.key, f"{type(exc).__name__}: {str(exc)[:200]}"))
        return exc

    def _row(
        self, info: _Call, entry: RouteEntry, adapter: Adapter, status: CallStatus, **fields: Any
    ) -> ProviderCallRecord:
        return ProviderCallRecord(
            provider=adapter.provider,
            adapter=entry.key,
            adapter_version=adapter.version,
            capability=info.capability.value,
            purpose=info.purpose,
            campaign_id=info.ctx.campaign_id,
            org_id=info.ctx.org_id,
            stage=info.ctx.stage,
            request_hash=info.request_hash,
            status=status,
            **fields,
        )

    def _cache_for(self, capability: Capability) -> Cache | None:
        if isinstance(self._cache, Mapping):
            return self._cache.get(capability)
        return self._cache

    async def _cache_get(self, cache: Cache, key: str, adapter: Adapter, request: Any) -> Any:
        try:
            data = await cache.get(key)
            if data is None:
                return _MISS
            revive = getattr(adapter, "from_cache", None)
            return revive(data, request) if revive else data
        except Exception as exc:  # a broken/stale cache entry must never fail the call
            log.warning("gateway.cache_get_failed", error=type(exc).__name__, detail=str(exc)[:200])
            return _MISS

    async def _cache_set(self, cache: Cache, key: str, value: Any, ttl_s: float) -> None:
        try:
            await cache.set(key, to_jsonable(value), ttl_s)
        except Exception as exc:
            log.warning("gateway.cache_set_failed", error=type(exc).__name__, detail=str(exc)[:200])


def _unpack(resp: Any) -> tuple[Any, float | None, float, str, str | None]:
    value, cost, units, unit_type, *rest = resp
    return (
        value,
        (float(cost) if cost is not None else None),
        float(units),
        str(unit_type),
        (rest[0] if rest else None),
    )


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _log_retry(state: RetryCallState) -> None:
    exc = state.outcome.exception() if state.outcome else None
    log.info("gateway.retry", attempt=state.attempt_number, error=type(exc).__name__, detail=str(exc)[:200])
