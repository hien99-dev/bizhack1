"""Core gateway types: capabilities, call context/result and the error taxonomy."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Capability(StrEnum):
    """What a provider call does; routes are keyed by capability + purpose."""

    DISCOVERY = "discovery"
    REGISTRY = "registry"
    FETCH = "fetch"
    RENDER = "render"
    SERP = "serp"
    SOCIAL_PROFILE = "social_profile"
    SOCIAL_EVENTS = "social_events"
    PERSON_SOURCE = "person_source"
    LINKEDIN = "linkedin"
    EMAIL_VERIFY = "email_verify"
    EMAIL_FIND = "email_find"
    LLM = "llm"


class CallContext(BaseModel):
    """Attribution for a call; campaign/org/stage are copied onto the ledger row.

    ``purpose`` is a free-form caller label (logged only); the ledger stores the
    route purpose passed to ``Gateway.run``.
    """

    model_config = ConfigDict(frozen=True)

    campaign_id: UUID | None = None
    org_id: UUID | None = None
    stage: str | None = None
    purpose: str | None = None


@dataclass(frozen=True, slots=True)
class CallResult[T]:
    """Outcome of ``Gateway.run``.

    ``adapter`` is the adapter name; ``route_key`` adds the model/actor qualifier
    (e.g. ``openrouter:z-ai/glm-5.3-flash``). ``cost_usd`` is actual cost when the
    provider reported it, otherwise the estimate (0 on cache hits).
    """

    value: T
    provider: str
    adapter: str
    cost_usd: float
    cache_hit: bool
    latency_ms: int
    fallback_used: bool
    route_key: str = ""
    external_run_id: str | None = None


class GatewayError(Exception):
    """Base gateway error. Adapters may attach cost already incurred and run IDs."""

    def __init__(
        self,
        message: str = "",
        *,
        cost_usd: float | None = None,
        status_code: int | None = None,
        external_run_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.cost_usd = cost_usd
        self.status_code = status_code
        self.external_run_id = external_run_id


class TransientError(GatewayError):
    """Retryable failure (timeouts, 429, 5xx). ``retry_after`` is in seconds."""

    def __init__(
        self,
        message: str = "",
        *,
        retry_after: float | None = None,
        cost_usd: float | None = None,
        status_code: int | None = None,
        external_run_id: str | None = None,
    ) -> None:
        super().__init__(message, cost_usd=cost_usd, status_code=status_code, external_run_id=external_run_id)
        self.retry_after = retry_after


class PermanentError(GatewayError):
    """Non-retryable failure for this adapter (4xx, failed run); router falls through."""


class SchemaError(GatewayError):
    """Output could not be parsed/validated even after the repair retry."""

    def __init__(self, message: str = "", *, raw: str | None = None, cost_usd: float | None = None) -> None:
        super().__init__(message, cost_usd=cost_usd)
        self.raw = raw


class BudgetExceeded(GatewayError):
    """A spend cap would be exceeded by the estimated cost of the call."""

    def __init__(self, scope: str, key: str, *, cap_usd: float, spent_usd: float, est_usd: float) -> None:
        super().__init__(
            f"{scope} budget exceeded for {key}: "
            f"spent {spent_usd:.6f} + est {est_usd:.6f} > cap {cap_usd:.6f}"
        )
        self.scope = scope
        self.key = key
        self.cap_usd = cap_usd
        self.spent_usd = spent_usd
        self.est_usd = est_usd


class NoRouteAvailable(GatewayError):
    """Every ranked adapter was missing, circuit-open or failed."""

    def __init__(self, capability: str, purpose: str, attempts: list[tuple[str, str]]) -> None:
        detail = "; ".join(f"{key}: {why}" for key, why in attempts) or "no enabled routes"
        super().__init__(f"no route available for {capability}/{purpose} ({detail})")
        self.capability = capability
        self.purpose = purpose
        self.attempts = attempts
