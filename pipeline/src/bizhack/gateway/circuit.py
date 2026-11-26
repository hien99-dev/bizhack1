"""In-process circuit breaker keyed by route key (adapter + model/actor)."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Literal

CircuitState = Literal["closed", "open", "half_open"]


class CircuitBreaker:
    """Opens when >= ``error_rate`` of the last ``window`` calls failed (after ``min_calls``).

    Stays open for ``open_for_s``; then one trial call is let through (half-open):
    success closes the circuit, failure re-opens it.
    """

    def __init__(
        self,
        *,
        window: int = 20,
        min_calls: int = 10,
        error_rate: float = 0.3,
        open_for_s: float = 15 * 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.window = window
        self.min_calls = min_calls
        self.error_rate = error_rate
        self.open_for_s = open_for_s
        self._clock = clock
        self._calls: defaultdict[str, deque[bool]] = defaultdict(lambda: deque(maxlen=window))
        self._open_until: dict[str, float] = {}
        self._half_open: set[str] = set()

    def state(self, key: str) -> CircuitState:
        until = self._open_until.get(key)
        if until is not None and self._clock() < until:
            return "open"
        if until is not None or key in self._half_open:
            return "half_open"
        return "closed"

    def is_open(self, key: str) -> bool:
        """True while open; moves an expired circuit to half-open (allowing a trial)."""
        until = self._open_until.get(key)
        if until is None:
            return False
        if self._clock() < until:
            return True
        del self._open_until[key]
        self._half_open.add(key)
        return False

    def record(self, key: str, ok: bool) -> None:
        if key in self._half_open:
            self._half_open.discard(key)
            if ok:
                self._calls[key].clear()
            else:
                self._trip(key)
            return
        calls = self._calls[key]
        calls.append(ok)
        if len(calls) >= self.min_calls and calls.count(False) / len(calls) >= self.error_rate:
            self._trip(key)

    def _trip(self, key: str) -> None:
        self._open_until[key] = self._clock() + self.open_for_s
        self._calls[key].clear()
