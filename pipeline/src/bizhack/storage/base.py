"""BlobStore protocol, key rules and gzip helpers shared by every backend."""

from __future__ import annotations

import gzip
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

# Keys are relative, slash-separated paths: letters, digits and . _ - = segments; no '..' segments.
_KEY = re.compile(r"^[A-Za-z0-9_=\-][A-Za-z0-9_.=\-]*(/[A-Za-z0-9_=\-][A-Za-z0-9_.=\-]*)*$")
MAX_KEY_LENGTH = 512
TEXT_CONTENT_TYPE = "text/plain; charset=utf-8"


class BlobKeyError(ValueError):
    """The key is not a safe relative path."""


@dataclass(frozen=True, slots=True)
class BlobInfo:
    """Metadata of a stored object. ``size_bytes`` and ``sha256`` describe the uncompressed bytes."""

    key: str
    size_bytes: int
    sha256: str
    content_type: str
    created_at: datetime | None = None
    expires_at: datetime | None = None


@runtime_checkable
class BlobStore(Protocol):
    """Content store for page text and raw payloads (PLAN.md "Database portability").

    ``get`` / ``exists`` treat expired objects as absent. ``put`` overwrites.
    """

    async def put(
        self,
        key: str,
        data: bytes | str,
        *,
        content_type: str | None = None,
        expires_at: datetime | None = None,
    ) -> BlobInfo: ...

    async def get(self, key: str) -> bytes | None: ...

    async def get_text(self, key: str) -> str | None: ...

    async def info(self, key: str) -> BlobInfo | None: ...

    async def exists(self, key: str) -> bool: ...

    async def delete(self, key: str) -> bool: ...


def validate_key(key: str) -> str:
    if not isinstance(key, str) or not key or len(key) > MAX_KEY_LENGTH or not _KEY.match(key):
        raise BlobKeyError(f"invalid blob key {key!r} (relative a-z0-9._-= path segments)")
    if any(seg in (".", "..") for seg in key.split("/")):
        raise BlobKeyError(f"invalid blob key {key!r}")
    return key


def to_bytes(data: bytes | str) -> tuple[bytes, str | None]:
    """Encode text as UTF-8; returns (bytes, default content type)."""
    if isinstance(data, str):
        return data.encode("utf-8"), TEXT_CONTENT_TYPE
    if isinstance(data, bytes | bytearray | memoryview):
        return bytes(data), None
    raise TypeError(f"blob data must be bytes or str, not {type(data).__name__}")


def compress(data: bytes) -> bytes:
    """Deterministic gzip (mtime 0), so equal content gives equal stored bytes."""
    return gzip.compress(data, compresslevel=6, mtime=0)


def decompress(data: bytes) -> bytes:
    return gzip.decompress(data)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def page_text_key(content_hash: str) -> str:
    """Conventional key for a crawled page's extracted text (page.storage_key)."""
    return validate_key(f"page-text/{content_hash.removeprefix('sha256:')}.txt")
