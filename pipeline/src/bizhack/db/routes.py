"""routes.yaml <-> provider_route / model_route.

``seed_routes`` upserts the YAML seed (llm chains -> model_route, every other capability ->
provider_route); ``load_route_overrides`` reads the tables back as a dict for
``RouteTable.with_overrides()``, so console toggles (enabled, rank) take effect in the gateway.

Mapping (the same as web/scripts/gen-seeds.mjs): model_route.provider_params = params.provider
merged with any non-core params; reasoning {enabled: false} -> 'off', {effort: x} -> x.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from bizhack.gateway.routes import RouteEntry, RouteTable
from bizhack.gateway.types import Capability

# Adapter name -> provider (matches each built adapter's ``provider`` attribute; see tests).
ADAPTER_PROVIDERS: dict[str, str] = {
    "openrouter": "openrouter",
    "apify_actor": "apify",
    "apify_scraperlink_serp": "apify",
    "kaix_maps": "apify",
    "apify_instagram_profile": "apify",
    "serper": "serper",
    "reoon": "reoon",
    "linkedin_xray": "internal",  # SERP-based, implemented by the people module
    "dataforseo_maps_serp": "dataforseo",
    "dataforseo_listings": "dataforseo",
    "gosom": "self_hosted",
}
LLM_CORE_PARAMS = ("model", "price_in", "price_out", "max_tokens", "reasoning", "provider")
REASONING_LEVELS = ("off", "low", "medium", "high")

type Conn = psycopg.Connection[Any]


@dataclass(frozen=True, slots=True)
class ProviderRouteRow:
    capability: str
    purpose: str
    country: str | None
    rank: int
    provider: str
    adapter: str
    params: dict[str, Any]
    enabled: bool
    note: str | None


@dataclass(frozen=True, slots=True)
class ModelRouteRow:
    purpose: str
    rank: int
    endpoint: str
    model_id: str
    provider_params: dict[str, Any]
    reasoning: str
    max_tokens: int | None
    price_in_per_mtok: float | None
    price_out_per_mtok: float | None
    enabled: bool
    note: str | None


@dataclass(slots=True)
class SeedRoutesResult:
    provider_routes: int = 0
    model_routes: int = 0
    pruned: int = 0
    rows: list[ProviderRouteRow | ModelRouteRow] = field(default_factory=list)


def reasoning_level(value: Any) -> str:
    if not isinstance(value, Mapping) or value.get("enabled") is False:
        return "off"
    effort = value.get("effort")
    if isinstance(effort, str) and effort in REASONING_LEVELS[1:]:
        return effort
    return "medium" if value.get("enabled") is True else "off"


def reasoning_params(level: str) -> dict[str, Any]:
    return {"enabled": False} if level == "off" else {"effort": level}


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def model_row(purpose: str, rank: int, entry: RouteEntry) -> ModelRouteRow:
    params = dict(entry.params)
    model_id = params.get("model")
    if not isinstance(model_id, str) or not model_id:
        raise ValueError(f"llm.{purpose}[{rank}] has no model")
    extra = {k: v for k, v in params.items() if k not in LLM_CORE_PARAMS}
    max_tokens = params.get("max_tokens")
    return ModelRouteRow(
        purpose=purpose,
        rank=rank,
        endpoint=entry.adapter,
        model_id=model_id,
        provider_params={**dict(params.get("provider") or {}), **extra},
        reasoning=reasoning_level(params.get("reasoning")),
        max_tokens=int(max_tokens) if isinstance(max_tokens, int) else None,
        price_in_per_mtok=_num(params.get("price_in")),
        price_out_per_mtok=_num(params.get("price_out")),
        enabled=entry.enabled,
        note=entry.note,
    )


def route_rows(
    table: RouteTable | None = None,
    *,
    path: str | Path | None = None,
    variables: Mapping[str, str] | None = None,
) -> tuple[list[ProviderRouteRow], list[ModelRouteRow]]:
    """Rows for the tables from a RouteTable (default: routes.yaml with env placeholders)."""
    table = table or RouteTable.from_yaml(path, variables=variables)
    providers: list[ProviderRouteRow] = []
    models: list[ModelRouteRow] = []
    keys = table.keys()  # RouteTable is not a mapping
    for cap, purpose in keys:
        for rank, entry in enumerate(table.chain(cap, purpose)):
            if cap is Capability.LLM:
                models.append(model_row(purpose, rank, entry))
                continue
            for country in entry.countries or (None,):
                providers.append(
                    ProviderRouteRow(
                        capability=cap.value,
                        purpose=purpose,
                        country=country.upper() if country else None,
                        rank=rank,
                        provider=ADAPTER_PROVIDERS.get(entry.adapter, entry.adapter),
                        adapter=entry.adapter,
                        params=dict(entry.params),
                        enabled=entry.enabled,
                        note=entry.note,
                    )
                )
    return providers, models


def seed_routes(
    conn: Conn,
    *,
    table: RouteTable | None = None,
    path: str | Path | None = None,
    variables: Mapping[str, str] | None = None,
    keep_toggles: bool = False,
    prune: bool = False,
) -> SeedRoutesResult:
    """Upsert the seed routes in one transaction.

    ``keep_toggles`` keeps ``enabled`` and ``rank`` of rows that already exist (console edits);
    ``prune`` deletes rows of seeded (capability, purpose) chains that are no longer in the seed.
    """
    providers, models = route_rows(table, path=path, variables=variables)
    result = SeedRoutesResult(rows=[*providers, *models])
    toggles_p = "" if keep_toggles else ", rank = excluded.rank, enabled = excluded.enabled"
    toggles_m = toggles_p
    with conn.transaction():
        for r in providers:
            conn.execute(
                f"""
                insert into provider_route (capability, purpose, country, rank, provider, adapter, params,
                                            enabled, note)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict on constraint provider_route_natural_key do update
                set provider = excluded.provider, params = excluded.params, note = excluded.note{toggles_p}
                """,
                (
                    r.capability,
                    r.purpose,
                    r.country,
                    r.rank,
                    r.provider,
                    r.adapter,
                    Jsonb(r.params),
                    r.enabled,
                    r.note,
                ),
            )
            result.provider_routes += 1
        for r in models:
            conn.execute(
                f"""
                insert into model_route (purpose, rank, endpoint, model_id, provider_params, reasoning,
                                         max_tokens, price_in_per_mtok, price_out_per_mtok, enabled, note)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict on constraint model_route_natural_key do update
                set provider_params = excluded.provider_params, max_tokens = excluded.max_tokens,
                    price_in_per_mtok = excluded.price_in_per_mtok,
                    price_out_per_mtok = excluded.price_out_per_mtok, note = excluded.note{toggles_m}
                """,
                (
                    r.purpose,
                    r.rank,
                    r.endpoint,
                    r.model_id,
                    Jsonb(r.provider_params),
                    r.reasoning,
                    r.max_tokens,
                    r.price_in_per_mtok,
                    r.price_out_per_mtok,
                    r.enabled,
                    r.note,
                ),
            )
            result.model_routes += 1
        if prune:
            result.pruned = _prune(conn, providers, models)
    return result


def _prune(conn: Conn, providers: list[ProviderRouteRow], models: list[ModelRouteRow]) -> int:
    pruned = 0
    keep_p = {(r.capability, r.purpose, r.country, _route_key(r.adapter, r.params)) for r in providers}
    chains = {(r.capability, r.purpose) for r in providers}
    for rid, cap, purpose, country, key in conn.execute(
        "select id, capability, purpose, country, route_key from provider_route"
    ).fetchall():
        if (cap, purpose) in chains and (cap, purpose, country, key) not in keep_p:
            conn.execute("delete from provider_route where id = %s", (rid,))
            pruned += 1
    keep_m = {(r.purpose, r.endpoint, r.model_id, r.reasoning) for r in models}
    purposes = {r.purpose for r in models}
    for rid, purpose, endpoint, model_id, reasoning in conn.execute(
        "select id, purpose, endpoint, model_id, reasoning from model_route"
    ).fetchall():
        if purpose in purposes and (purpose, endpoint, model_id, reasoning) not in keep_m:
            conn.execute("delete from model_route where id = %s", (rid,))
            pruned += 1
    return pruned


def _route_key(adapter: str, params: Mapping[str, Any]) -> str:
    qualifier = params.get("model") or params.get("actor_id")
    return f"{adapter}:{qualifier}" if qualifier else adapter


def load_route_overrides(conn: Conn) -> dict[str, Any]:
    """provider_route + model_route as ``{"routes": {capability: {purpose: [entries]}}}``.

    Chains are in rank order and include disabled rows (``enabled: false``), so feeding the result
    to ``RouteTable.with_overrides`` replaces exactly the chains present in the database. Rows whose
    circuit is open (``circuit_until`` in the future) are disabled.
    """
    routes: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for cap, purpose, country, adapter, params, enabled, note in conn.execute(
        """
        select capability, purpose, country, adapter, params,
               enabled and not (circuit_state = 'open' and coalesce(circuit_until > now(), true)), note
        from provider_route
        order by capability, purpose, rank, country nulls first, route_key
        """
    ).fetchall():
        entry: dict[str, Any] = {
            "adapter": adapter,
            "params": params or {},
            "enabled": bool(enabled),
            "note": note,
        }
        if country:
            entry["countries"] = [country.lower()]
        routes.setdefault(cap, {}).setdefault(purpose, []).append(entry)
    for (
        purpose,
        endpoint,
        model_id,
        pparams,
        reasoning,
        max_tokens,
        p_in,
        p_out,
        enabled,
        note,
    ) in conn.execute(
        """
        select purpose, endpoint, model_id, provider_params, reasoning, max_tokens, price_in_per_mtok,
               price_out_per_mtok, enabled, note
        from model_route
        order by purpose, rank, model_id
        """
    ).fetchall():
        params: dict[str, Any] = {"model": model_id, "reasoning": reasoning_params(reasoning)}
        if p_in is not None:
            params["price_in"] = float(p_in)
        if p_out is not None:
            params["price_out"] = float(p_out)
        if max_tokens is not None:
            params["max_tokens"] = int(max_tokens)
        if pparams:
            params["provider"] = dict(pparams)
        entry = {"adapter": endpoint, "params": params, "enabled": bool(enabled), "note": note}
        routes.setdefault(Capability.LLM.value, {}).setdefault(purpose, []).append(entry)
    return {"routes": routes}
