"""Ranked adapter chains per (capability, purpose), seeded from YAML and overridable by dict.

Layout (YAML or dict)::

    routes:
      <capability>:
        <purpose>:
          - {adapter: <name>, params: {...}, enabled: true, countries: [rs, hr], note: "..."}

List order is rank. ``countries`` (optional) restricts an entry to those ISO-2
codes. A purpose without its own chain falls back to the ``default`` chain.
String values may use ``${NAME}`` / ``${NAME:-fallback}`` placeholders.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from bizhack.gateway.types import Capability

DEFAULT_ROUTES_PATH = Path(__file__).with_name("routes.yaml")
DEFAULT_PURPOSE = "default"
_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


class RouteEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    adapter: str
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    countries: tuple[str, ...] | None = None
    note: str | None = None  # console note (provider_route.note / model_route.note); not used for routing

    @field_validator("countries")
    @classmethod
    def _lower(cls, v: tuple[str, ...] | None) -> tuple[str, ...] | None:
        return tuple(c.lower() for c in v) if v is not None else None

    @property
    def key(self) -> str:
        """Identity for circuit breaking and the ledger, e.g. ``openrouter:z-ai/glm-5.3-flash``."""
        qualifier = self.params.get("model") or self.params.get("actor_id")
        return f"{self.adapter}:{qualifier}" if qualifier else self.adapter

    def allows(self, country: str | None) -> bool:
        return self.countries is None or country is None or country.lower() in self.countries


type RouteKey = tuple[Capability, str]


class RouteTable:
    def __init__(self, routes: Mapping[RouteKey, Sequence[RouteEntry]] | None = None) -> None:
        self._routes: dict[RouteKey, tuple[RouteEntry, ...]] = {
            (Capability(cap), purpose): tuple(entries) for (cap, purpose), entries in (routes or {}).items()
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RouteTable:
        body = data.get("routes", data) if isinstance(data, Mapping) else data
        routes: dict[RouteKey, tuple[RouteEntry, ...]] = {}
        for cap_name, purposes in (body or {}).items():
            cap = Capability(cap_name)
            for purpose, entries in (purposes or {}).items():
                routes[(cap, str(purpose))] = tuple(RouteEntry.model_validate(e) for e in entries or ())
        return cls(routes)

    @classmethod
    def from_yaml(
        cls, path: str | Path | None = None, *, variables: Mapping[str, str] | None = None
    ) -> RouteTable:
        """Load YAML; placeholders resolve from ``variables``, then the environment, then the fallback."""
        data = yaml.safe_load(Path(path or DEFAULT_ROUTES_PATH).read_text(encoding="utf-8")) or {}
        return cls.from_dict(interpolate(data, variables))

    def with_overrides(self, data: Mapping[str, Any]) -> RouteTable:
        """Return a copy where chains present in ``data`` replace the existing ones."""
        merged = dict(self._routes)
        merged.update(RouteTable.from_dict(data)._routes)
        return RouteTable(merged)

    def chain(self, capability: Capability | str, purpose: str) -> tuple[RouteEntry, ...]:
        cap = Capability(capability)
        found = self._routes.get((cap, purpose))
        if found is None:
            found = self._routes.get((cap, DEFAULT_PURPOSE), ())
        return found

    def resolve(
        self, capability: Capability | str, purpose: str, *, country: str | None = None
    ) -> list[RouteEntry]:
        """Enabled entries for the purpose (or ``default``), filtered by country, in rank order."""
        return [e for e in self.chain(capability, purpose) if e.enabled and e.allows(country)]

    def keys(self) -> list[RouteKey]:
        return list(self._routes)


def interpolate(data: Any, variables: Mapping[str, str] | None = None) -> Any:
    """Recursively substitute ``${NAME}`` / ``${NAME:-fallback}`` in string values."""
    if isinstance(data, str):
        return _PLACEHOLDER.sub(lambda m: _lookup(m, variables or {}), data)
    if isinstance(data, Mapping):
        return {k: interpolate(v, variables) for k, v in data.items()}
    if isinstance(data, list):
        return [interpolate(v, variables) for v in data]
    return data


def _lookup(match: re.Match[str], variables: Mapping[str, str]) -> str:
    name, fallback = match.group(1), match.group(2)
    value = variables.get(name) or os.environ.get(name) or fallback
    if value is None:
        raise ValueError(f"route placeholder ${{{name}}} has no value and no fallback")
    return value
