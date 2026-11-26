"""PostgresBlobStore: gzip-compressed objects in table ``blob`` (the default backend)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bizhack.db.conn import AsyncDB, connection
from bizhack.storage.base import (
    BlobInfo,
    compress,
    decompress,
    sha256_hex,
    to_bytes,
    validate_key,
)

_LIVE = "(expires_at is null or expires_at > now())"


class PostgresBlobStore:
    """``db``: an AsyncConnectionPool, an AsyncConnection, or None for the shared ``get_pool()``."""

    backend = "postgres"

    def __init__(self, db: AsyncDB | None = None) -> None:
        self._db = db

    async def put(
        self,
        key: str,
        data: bytes | str,
        *,
        content_type: str | None = None,
        expires_at: datetime | None = None,
    ) -> BlobInfo:
        validate_key(key)
        raw, default_type = to_bytes(data)
        ctype = content_type or default_type or "application/octet-stream"
        async with connection(self._db) as conn:
            cur = await conn.execute(
                """
                insert into blob (key, content, content_type, size_bytes, sha256, expires_at)
                values (%s, %s, %s, %s, %s, %s)
                on conflict (key) do update
                set content = excluded.content, content_type = excluded.content_type,
                    size_bytes = excluded.size_bytes, sha256 = excluded.sha256,
                    expires_at = excluded.expires_at, created_at = now()
                returning created_at
                """,
                (key, compress(raw), ctype, len(raw), sha256_hex(raw), expires_at),
            )
            row = await cur.fetchone()
        return BlobInfo(key, len(raw), sha256_hex(raw), ctype, row[0] if row else None, expires_at)

    async def get(self, key: str) -> bytes | None:
        validate_key(key)
        async with connection(self._db) as conn:
            cur = await conn.execute(f"select content from blob where key = %s and {_LIVE}", (key,))
            row: Any = await cur.fetchone()
        return decompress(bytes(row[0])) if row else None

    async def get_text(self, key: str) -> str | None:
        data = await self.get(key)
        return data.decode("utf-8") if data is not None else None

    async def info(self, key: str) -> BlobInfo | None:
        validate_key(key)
        async with connection(self._db) as conn:
            cur = await conn.execute(
                f"""
                select key, size_bytes, sha256, content_type, created_at, expires_at
                from blob where key = %s and {_LIVE}
                """,
                (key,),
            )
            row = await cur.fetchone()
        return BlobInfo(*row) if row else None

    async def exists(self, key: str) -> bool:
        validate_key(key)
        async with connection(self._db) as conn:
            cur = await conn.execute(f"select exists (select from blob where key = %s and {_LIVE})", (key,))
            row = await cur.fetchone()
        return bool(row and row[0])

    async def delete(self, key: str) -> bool:
        validate_key(key)
        async with connection(self._db) as conn:
            cur = await conn.execute("delete from blob where key = %s", (key,))
        return cur.rowcount > 0

    async def purge_expired(self) -> int:
        """Delete expired objects; returns how many."""
        async with connection(self._db) as conn:
            cur = await conn.execute("delete from blob where expires_at <= now()")
        return cur.rowcount
