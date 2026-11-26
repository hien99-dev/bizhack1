"""Runtime wiring for a campaign run: database URL, settings, pool and the provider gateway.

``open_runtime()`` builds everything from the environment (and pipeline/.env)::

    async with open_runtime() as rt:
        await run_campaign(campaign_id, db=rt.pool, gateway=rt.gateway)

Routes: routes.yaml, overridden by the console's provider_route / model_route rows when the
database has them (bizhack.db.routes.load_route_overrides). LLM responses are cached in llm_cache.
Secrets stay inside Settings (SecretStr); nothing here prints them.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import psycopg
import structlog
from psycopg_pool import AsyncConnectionPool

from bizhack.db.conn import pool_max_size
from bizhack.gateway import Capability, Gateway, PostgresCache, PostgresLedger, RouteTable, Settings
from bizhack.gateway.factory import build_gateway, route_variables

log = structlog.get_logger("bizhack.campaign")

PIPELINE_DIR = Path(__file__).resolve().parents[3]
DOTENV = PIPELINE_DIR / ".env"
# Path of the .env file to read; set it to an empty string to read none (the test suite does).
ENV_FILE_VAR = "BIZHACK_ENV_FILE"
LOCAL_DATABASE_URL = "postgresql://bizhack:bizhack@localhost:54330/bizhack"
HTTP_TIMEOUT_S = 120.0


def env_file() -> Path | None:
    """The .env file settings are read from: $BIZHACK_ENV_FILE ('' = none), else pipeline/.env."""
    raw = os.environ.get(ENV_FILE_VAR)
    if raw is not None:
        return Path(raw) if raw.strip() else None
    return DOTENV if DOTENV.is_file() else None


def load_settings() -> Settings:
    """Provider settings from the environment, then the .env file (environment wins)."""
    path = env_file()
    return Settings(_env_file=path if path is not None and path.is_file() else None)  # type: ignore[call-arg]


def resolve_database_url(explicit: str | None = None, settings: Settings | None = None) -> str:
    """``explicit``, else $DATABASE_URL, else DATABASE_URL from the .env file."""
    for candidate in (explicit, os.environ.get("DATABASE_URL")):
        if candidate and candidate.strip():
            return candidate.strip()
    settings = settings or load_settings()
    if settings.database_url and settings.database_url.strip():
        return settings.database_url.strip()
    raise RuntimeError(f"DATABASE_URL is not set (local compose database: {LOCAL_DATABASE_URL})")


def provider_status(settings: Settings) -> dict[str, bool]:
    """Which provider credentials are configured (names only, never values)."""
    return {
        "openrouter": settings.openrouter_api_key is not None,
        "apify": settings.apify_token is not None,
        "reoon": settings.reoon_api_key is not None,
    }


def _load_db_routes(url: str) -> dict[str, Any]:
    from bizhack.db.routes import load_route_overrides

    with psycopg.connect(url, connect_timeout=10) as conn:
        return load_route_overrides(conn)


async def build_routes(url: str | None, settings: Settings, *, db_routes: bool = True) -> RouteTable:
    routes = RouteTable.from_yaml(variables=route_variables(settings))
    if not db_routes or url is None:
        return routes
    try:
        overrides = await asyncio.to_thread(_load_db_routes, url)
    except psycopg.Error as exc:  # e.g. an old schema without the route tables: keep routes.yaml
        log.warning("campaign.db_routes_unavailable", error=type(exc).__name__)
        return routes
    if overrides.get("routes"):
        routes = routes.with_overrides(overrides)
    return routes


@dataclass
class Runtime:
    url: str
    pool: AsyncConnectionPool[Any]
    gateway: Gateway
    settings: Settings
    client: httpx.AsyncClient


@asynccontextmanager
async def open_runtime(
    database_url: str | None = None,
    *,
    settings: Settings | None = None,
    pool_size: int | None = None,
    db_routes: bool = True,
) -> AsyncIterator[Runtime]:
    """Pool + gateway (PostgresLedger, LLM cache in llm_cache) for one campaign run; closes both."""
    settings = settings or load_settings()
    url = resolve_database_url(database_url, settings)
    pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
        url,
        min_size=1,
        max_size=pool_size or pool_max_size(),
        open=False,
        check=AsyncConnectionPool.check_connection,
        name="bizhack-campaign",
    )
    await pool.open()
    client = httpx.AsyncClient(timeout=httpx.Timeout(HTTP_TIMEOUT_S))
    try:
        routes = await build_routes(url, settings, db_routes=db_routes)
        gateway = build_gateway(
            settings,
            client,
            PostgresLedger(pool),
            cache={Capability.LLM: PostgresCache(pool, "llm_cache")},
            routes=routes,
        )
        log.info(
            "campaign.runtime",
            adapters=sorted(gateway.adapters),
            providers=provider_status(settings),
            db_routes=db_routes,
        )
        yield Runtime(url=url, pool=pool, gateway=gateway, settings=settings, client=client)
    finally:
        await client.aclose()
        await pool.close()
