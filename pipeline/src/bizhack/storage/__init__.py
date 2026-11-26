"""Blob storage for page text and raw payloads (PLAN.md "Database portability").

``get_blob_store()`` picks the backend from the environment:

- ``BLOB_STORE=postgres`` (default): table ``blob``, gzip, via ``DATABASE_URL`` (or a given pool).
- ``BLOB_STORE=filesystem``: files under ``BLOB_DIR`` (default ``<repo>/.data/blobs``).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from bizhack.db.conn import AsyncDB
from bizhack.storage.base import BlobInfo, BlobKeyError, BlobStore, page_text_key, validate_key
from bizhack.storage.filesystem import FilesystemBlobStore
from bizhack.storage.postgres import PostgresBlobStore

DEFAULT_BLOB_DIR = Path(__file__).resolve().parents[4] / ".data" / "blobs"
BACKENDS = ("postgres", "filesystem")


def get_blob_store(env: Mapping[str, str] | None = None, *, db: AsyncDB | None = None) -> BlobStore:
    """BlobStore from ``BLOB_STORE`` / ``BLOB_DIR`` (``env`` defaults to ``os.environ``).

    For postgres, ``db`` (pool or connection) is used when given, else the shared ``get_pool()``.
    """
    env = os.environ if env is None else env
    backend = (env.get("BLOB_STORE") or "postgres").strip().lower()
    if backend == "postgres":
        return PostgresBlobStore(db)
    if backend == "filesystem":
        root = (env.get("BLOB_DIR") or "").strip()
        return FilesystemBlobStore(root or DEFAULT_BLOB_DIR)
    raise ValueError(f"BLOB_STORE must be one of {', '.join(BACKENDS)} (got {backend!r})")


__all__ = [
    "BACKENDS",
    "BlobInfo",
    "BlobKeyError",
    "BlobStore",
    "FilesystemBlobStore",
    "PostgresBlobStore",
    "get_blob_store",
    "page_text_key",
    "validate_key",
]
