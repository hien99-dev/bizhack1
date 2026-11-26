"""Content-addressed response caches (sha256 keys, TTL). ``None`` values are never cached."""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from typing import Any, Protocol

from psycopg import sql
from psycopg.types.json import Jsonb

from bizhack.gateway.pgconn import AsyncDB, connection

CACHE_TABLES = frozenset({"llm_cache", "serp_cache"})


class Cache(Protocol):
    async def get(self, key: str) -> Any | None: ...

    async def set(self, key: str, value: Any, ttl_s: float) -> None: ...


class InMemoryCache:
    """Process-local cache; values are deep-copied in and out."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._data: dict[str, tuple[Any, float]] = {}

    async def get(self, key: str) -> Any | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if self._clock() >= expires_at:
            del self._data[key]
            return None
        return copy.deepcopy(value)

    async def set(self, key: str, value: Any, ttl_s: float) -> None:
        if value is None:
            return
        self._data[key] = (copy.deepcopy(value), self._clock() + ttl_s)

    def __len__(self) -> int:
        return len(self._data)


class PostgresCache:
    """Cache table with columns (key text PK, value jsonb, created_at, expires_at)."""

    def __init__(self, db: AsyncDB, table: str = "llm_cache", *, schema: str = "public") -> None:
        if table not in CACHE_TABLES:
            raise ValueError(f"unknown cache table {table!r}; expected one of {sorted(CACHE_TABLES)}")
        self._db = db
        ident = sql.Identifier(schema, table)
        self._select = sql.SQL(
            "SELECT value FROM {} WHERE key = %s AND (expires_at IS NULL OR expires_at > now())"
        ).format(ident)
        self._upsert = sql.SQL(
            "INSERT INTO {} (key, value, created_at, expires_at) "
            "VALUES (%s, %s, now(), now() + make_interval(secs => %s)) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, "
            "created_at = EXCLUDED.created_at, expires_at = EXCLUDED.expires_at"
        ).format(ident)

    async def get(self, key: str) -> Any | None:
        async with connection(self._db) as conn:
            cur = await conn.execute(self._select, [key])
            row = await cur.fetchone()
        return row[0] if row else None

    async def set(self, key: str, value: Any, ttl_s: float) -> None:
        if value is None:
            return
        async with connection(self._db) as conn:
            await conn.execute(self._upsert, [key, Jsonb(value), float(ttl_s)])
