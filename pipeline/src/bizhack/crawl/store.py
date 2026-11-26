"""Page-text storage for the crawl, on bizhack.storage's BlobStore (put(key, data) / get(key)).

``default_blob_store(db)`` is ``bizhack.storage.get_blob_store(db=db)`` (BLOB_STORE=postgres,
the default, or filesystem). Keys are content-addressed (``page-text/<sha256>.txt``), so identical
text is stored once. ``MemoryBlobStore`` is an in-process stand-in for tests and dry runs.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from bizhack.gateway.pgconn import AsyncDB
from bizhack.storage import get_blob_store
from bizhack.storage import page_text_key as _storage_page_text_key

TEXT_CONTENT_TYPE = "text/markdown; charset=utf-8"


@runtime_checkable
class BlobStore(Protocol):
    """The subset of bizhack.storage.BlobStore the stages use."""

    async def put(self, key: str, data: bytes | str, **kwargs: Any) -> Any: ...

    async def get(self, key: str) -> bytes | None: ...


def page_text_key(content_hash: str) -> str:
    return _storage_page_text_key(content_hash)


class MemoryBlobStore:
    """In-process store for tests and dry runs."""

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    async def put(self, key: str, data: bytes | str, **kwargs: Any) -> None:
        self.data[key] = data.encode("utf-8") if isinstance(data, str) else bytes(data)

    async def get(self, key: str) -> bytes | None:
        return self.data.get(key)


def default_blob_store(db: AsyncDB) -> BlobStore:
    return get_blob_store(db=db)


async def put_text(store: BlobStore, key: str, text: str, *, expires_at: datetime | None = None) -> None:
    await store.put(key, text.encode("utf-8"), content_type=TEXT_CONTENT_TYPE, expires_at=expires_at)


async def get_text(store: BlobStore, key: str | None) -> str | None:
    if not key:
        return None
    data = await store.get(key)
    if data is None:
        return None
    return data.decode("utf-8", errors="replace") if isinstance(data, bytes | bytearray) else str(data)
