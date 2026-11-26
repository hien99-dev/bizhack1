"""Lazy process-wide async Postgres pool built from ``DATABASE_URL``."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

# The plan caps each process at 5 connections on the Supabase session pooler.
DEFAULT_POOL_MAX_SIZE = 5

_pool: AsyncConnectionPool | None = None


def database_url() -> str:
    """Return ``DATABASE_URL`` or raise if it is unset or empty."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def pool_max_size() -> int:
    """Pool size from ``DB_POOL_MAX_SIZE`` (default 5; empty counts as unset)."""
    size = int(os.environ.get("DB_POOL_MAX_SIZE", "").strip() or DEFAULT_POOL_MAX_SIZE)
    if size < 1:
        raise ValueError("DB_POOL_MAX_SIZE must be >= 1")
    return size


async def get_pool() -> AsyncConnectionPool:
    """Return the shared pool, creating and opening it on first use.

    Connections are checked on checkout (the pooler drops idle ones). Use
    ``async with (await get_pool()).connection() as conn:`` — the block commits on success.
    """
    global _pool
    if _pool is not None:
        return _pool
    pool = AsyncConnectionPool(
        database_url(),
        min_size=1,
        max_size=pool_max_size(),
        open=False,
        check=AsyncConnectionPool.check_connection,
        name="bizhack",
    )
    await pool.open()
    if _pool is None:
        _pool = pool
    else:  # another coroutine won the race while we were opening
        await pool.close()
    return _pool


async def close_pool() -> None:
    """Close the shared pool (if any); the next ``get_pool()`` opens a fresh one."""
    global _pool
    pool, _pool = _pool, None
    if pool is not None:
        await pool.close()


type AsyncDB = AsyncConnection[Any] | AsyncConnectionPool[Any]


@asynccontextmanager
async def connection(db: AsyncDB | None = None) -> AsyncIterator[AsyncConnection[Any]]:
    """Yield a connection inside a transaction that commits on success.

    ``db`` may be a pool (its context commits), a bare connection (a transaction block, or a
    savepoint if the caller already opened one) or None (the shared ``get_pool()``).
    """
    if db is None:
        db = await get_pool()
    if isinstance(db, AsyncConnectionPool):
        async with db.connection() as conn:
            yield conn
    else:
        async with db.transaction():
            yield db
