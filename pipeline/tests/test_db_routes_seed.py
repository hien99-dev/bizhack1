"""routes.yaml -> provider_route / model_route (bizhack db seed-routes) and back (load_route_overrides)."""

from __future__ import annotations

from typing import Any

import httpx
import psycopg
import pytest

from bizhack.db.routes import (
    ADAPTER_PROVIDERS,
    load_route_overrides,
    reasoning_level,
    route_rows,
    seed_routes,
)
from bizhack.gateway import RouteTable, Settings
from bizhack.gateway.factory import build_adapters
from bizhack.gateway.types import Capability

DISCOVERY_CHAIN = [
    "kaix_maps:kaix~google-maps-places-scraper",
    "dataforseo_maps_serp",
    "dataforseo_listings",
    "apify_actor:alfalfa~google-maps-scraper",
    "apify_actor:scraperlink~google-maps-scraper",
    "apify_actor:compass~crawler-google-places",
    "gosom",
]
MODEL_PURPOSES = {"qualify", "qualify_escalate", "extract_people", "compile", "vision", "draft_email"}


def _table() -> RouteTable:
    return RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/frontier"})


def test_seed_has_full_discovery_chain_and_model_routes() -> None:
    table = _table()
    chain = table.chain(Capability.DISCOVERY, "maps")
    assert [e.key for e in chain] == DISCOVERY_CHAIN
    assert [e.enabled for e in chain] == [True] + [False] * 6  # only kaix is built and mapped
    assert all(e.note for e in chain)
    assert [e.adapter for e in table.chain(Capability.DISCOVERY, "sizing")] == ["dataforseo_listings"]
    keys = table.keys()  # RouteTable is not a mapping
    assert {p for c, p in keys if c is Capability.LLM} == MODEL_PURPOSES
    assert table.resolve("llm", "vision")[0].params["model"] == "google/gemini-3.1-flash-lite"


def test_adapter_provider_map_matches_built_adapters() -> None:
    settings = Settings(
        _env_file=None, openrouter_api_key="k", serper_api_key="k", apify_token="k", reoon_api_key="k"
    )
    built = build_adapters(settings, httpx.AsyncClient())
    for name, adapter in built.items():
        assert ADAPTER_PROVIDERS[name] == adapter.provider, name
    table = _table()
    keys = table.keys()
    routed = {e.adapter for key in keys for e in table.chain(*key)}
    assert routed <= set(ADAPTER_PROVIDERS)


def test_route_rows_mapping() -> None:
    providers, models = route_rows(_table())
    assert len({(r.capability, r.purpose, r.rank, r.country) for r in providers}) == len(providers)
    kaix = next(r for r in providers if r.capability == "discovery" and r.rank == 0)
    assert (kaix.provider, kaix.adapter, kaix.enabled, kaix.country) == ("apify", "kaix_maps", True, None)
    gosom = next(r for r in providers if r.adapter == "gosom")
    assert (gosom.provider, gosom.enabled) == ("self_hosted", False) and gosom.note
    glm = next(r for r in models if r.purpose == "qualify" and r.rank == 0)
    assert (glm.endpoint, glm.model_id, glm.reasoning, glm.max_tokens) == (
        "openrouter",
        "z-ai/glm-5.3-flash",
        "low",
        3000,
    )
    assert (glm.price_in_per_mtok, glm.price_out_per_mtok) == (0.12, 0.38)
    assert glm.provider_params["quantizations"] == ["fp8", "bf16"]
    compile_ = next(r for r in models if r.purpose == "compile")
    assert compile_.model_id == "x/frontier" and compile_.reasoning == "high"
    assert {r.purpose for r in models} == MODEL_PURPOSES


@pytest.mark.parametrize(
    ("value", "level"),
    [
        ({"enabled": False}, "off"),
        ({"effort": "low"}, "low"),
        ({"enabled": True}, "medium"),
        (None, "off"),
        ({"effort": "extreme"}, "off"),
    ],
)
def test_reasoning_level(value: Any, level: str) -> None:
    assert reasoning_level(value) == level


def test_countries_become_one_row_each() -> None:
    table = RouteTable.from_dict(
        {
            "serp": {
                "default": [
                    {"adapter": "serper", "countries": ["rs", "hr"]},
                    {"adapter": "apify_scraperlink_serp"},
                ]
            }
        }
    )
    providers, models = route_rows(table)
    assert [(r.country, r.rank) for r in providers] == [("RS", 0), ("HR", 0), (None, 1)]
    assert models == []


@pytest.mark.db
def test_seed_and_load_round_trip(pg_fresh_db: Any) -> None:
    url = pg_fresh_db()
    table = _table()
    with psycopg.connect(url) as conn:
        first = seed_routes(conn, table=table)
        again = seed_routes(conn, table=table)  # idempotent upsert
        assert (first.provider_routes, first.model_routes) == (again.provider_routes, again.model_routes)
        n_p = conn.execute("select count(*) from provider_route").fetchone()[0]  # type: ignore[index]
        n_m = conn.execute("select count(*) from model_route").fetchone()[0]  # type: ignore[index]
        assert (n_p, n_m) == (first.provider_routes, first.model_routes)
        notes = conn.execute("select count(*) from provider_route where note is not null").fetchone()[0]  # type: ignore[index]
        assert notes >= 8
        overrides = load_route_overrides(conn)
    rebuilt = RouteTable().with_overrides(overrides)
    assert set(rebuilt.keys()) == set(table.keys())
    seeded = table.keys()
    for key in seeded:
        want = [(e.key, e.enabled, e.params, e.note) for e in table.chain(*key)]
        got = [(e.key, e.enabled, e.params, e.note) for e in rebuilt.chain(*key)]
        assert got == want, key


@pytest.mark.db
def test_keep_toggles_prune_and_open_circuit(pg_fresh_db: Any) -> None:
    url = pg_fresh_db()
    with psycopg.connect(url) as conn:
        seed_routes(conn, table=_table())
        conn.execute("update provider_route set enabled = false, rank = 9 where adapter = 'serper'")
        conn.execute("update model_route set enabled = false where purpose = 'vision'")
        conn.execute(
            "insert into provider_route (capability, purpose, rank, provider, adapter) "
            "values ('serp', 'default', 5, 'x', 'stale_adapter'), ('registry', 'hr', 0, 'x', 'unrelated')"
        )
        seed_routes(conn, table=_table(), keep_toggles=True)
        assert conn.execute(
            "select enabled, rank from provider_route where adapter = 'serper'"
        ).fetchone() == (False, 9)
        assert conn.execute("select enabled from model_route where purpose = 'vision'").fetchone() == (False,)
        res = seed_routes(conn, table=_table(), prune=True)  # also resets the toggles
        assert res.pruned == 1  # stale_adapter in the seeded serp chain; 'registry' chain is not seeded
        assert conn.execute(
            "select enabled, rank from provider_route where adapter = 'serper'"
        ).fetchone() == (True, 1)
        assert conn.execute("select count(*) from provider_route where adapter = 'unrelated'").fetchone() == (
            1,
        )

        conn.execute(
            "update provider_route set circuit_state = 'open', circuit_until = now() + interval '1 hour' "
            "where adapter = 'serper'"
        )
        table = RouteTable().with_overrides(load_route_overrides(conn))
    assert [e.adapter for e in table.resolve("serp", "default")] == ["apify_scraperlink_serp"]
