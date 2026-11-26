"""Scripted adapter for tests of code that calls the gateway (no HTTP)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from bizhack.gateway.adapters.base import AdapterResponse
from bizhack.gateway.types import Capability


class FakeAdapter:
    """Each call consumes the next outcome: an exception is raised, anything else is returned.

    When outcomes run out, ``default`` is returned.
    """

    version = "test"

    def __init__(
        self,
        name: str,
        *,
        provider: str | None = None,
        capability: Capability | None = None,
        outcomes: Iterable[Any] = (),
        default: Any = None,
        cost_usd: float | None = 0.0,
        est_usd: float = 0.0,
    ) -> None:
        self.name = name
        self.provider = provider or name
        self.capability = capability
        self.default = default
        self.cost_usd = cost_usd
        self.est_usd = est_usd
        self._outcomes = list(outcomes)
        self.calls: list[tuple[Any, Mapping[str, Any]]] = []

    async def call(self, request: Any, params: Mapping[str, Any]) -> AdapterResponse:
        self.calls.append((request, params))
        outcome = self._outcomes.pop(0) if self._outcomes else self.default
        if isinstance(outcome, BaseException):
            raise outcome
        return AdapterResponse(outcome, self.cost_usd, 1, "call")

    def estimate(self, request: Any, params: Mapping[str, Any]) -> float:
        return self.est_usd
