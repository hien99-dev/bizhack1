"""Tiny helper so ledger/cache accept either an AsyncConnection or an AsyncConnectionPool."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

type AsyncDB = AsyncConnection[Any] | AsyncConnectionPool[Any]


@asynccontextmanager
async def connection(db: AsyncDB) -> AsyncIterator[AsyncConnection[Any]]:
    """Yield a connection inside a transaction that commits on success.

    For a pool the pool's own context commits; for a bare connection a
    transaction block (or savepoint, if the caller already opened one) is used.
    """
    if isinstance(db, AsyncConnectionPool):
        async with db.connection() as conn:
            yield conn
    else:
        async with db.transaction():
            yield db
