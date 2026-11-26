"""bizhack.storage: key rules, filesystem + Postgres backends, env factory."""

from __future__ import annotations

import gzip
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import AsyncConnection

from bizhack.storage import (
    BlobKeyError,
    BlobStore,
    FilesystemBlobStore,
    PostgresBlobStore,
    get_blob_store,
    page_text_key,
    validate_key,
)
from bizhack.storage.base import compress, sha256_hex

TEXT = "Дечја радионица у суботу — Kids workshop on Saturday. " * 20


@pytest.mark.parametrize("key", ["a", "page-text/abc.txt", "demo/x/y_z=1.json", "A-1/b.c.d"])
def test_valid_keys(key: str) -> None:
    assert validate_key(key) == key


@pytest.mark.parametrize(
    "key", ["", "/abs", "a/../b", "..", "a//b", "a/", ".hidden", "sp ace", "a\\b", "x" * 513, "ü"]
)
def test_invalid_keys(key: str) -> None:
    with pytest.raises(BlobKeyError):
        validate_key(key)


def test_page_text_key_and_deterministic_gzip() -> None:
    assert page_text_key("sha256:" + "a" * 64) == f"page-text/{'a' * 64}.txt"
    assert compress(b"x" * 100) == compress(b"x" * 100)
    assert gzip.decompress(compress(b"hello")) == b"hello"


def test_factory_from_env(tmp_path: Path) -> None:
    assert isinstance(get_blob_store({}), PostgresBlobStore)
    assert isinstance(get_blob_store({"BLOB_STORE": "postgres"}), PostgresBlobStore)
    fs = get_blob_store({"BLOB_STORE": "Filesystem", "BLOB_DIR": str(tmp_path)})
    assert isinstance(fs, FilesystemBlobStore) and fs.root == tmp_path.resolve()
    assert isinstance(get_blob_store({"BLOB_STORE": "filesystem"}), FilesystemBlobStore)
    with pytest.raises(ValueError, match="BLOB_STORE"):
        get_blob_store({"BLOB_STORE": "s3"})


async def _exercise(store: BlobStore) -> None:
    assert isinstance(store, BlobStore)
    info = await store.put("page-text/one.txt", TEXT)
    assert info.size_bytes == len(TEXT.encode()) and info.sha256 == sha256_hex(TEXT.encode())
    assert info.content_type.startswith("text/plain")
    assert await store.get_text("page-text/one.txt") == TEXT
    assert await store.exists("page-text/one.txt")
    got = await store.info("page-text/one.txt")
    assert got is not None and (got.size_bytes, got.sha256) == (info.size_bytes, info.sha256)

    await store.put("raw/p.bin", b"\x00\x01\x02", content_type="application/x-test")
    assert await store.get("raw/p.bin") == b"\x00\x01\x02"
    assert (await store.info("raw/p.bin")).content_type == "application/x-test"  # type: ignore[union-attr]

    await store.put("page-text/one.txt", "v2")  # overwrite
    assert await store.get_text("page-text/one.txt") == "v2"

    past = datetime.now(UTC) - timedelta(seconds=1)
    await store.put("tmp/expired", "gone", expires_at=past)
    assert await store.get("tmp/expired") is None
    assert not await store.exists("tmp/expired")
    assert await store.info("tmp/expired") is None
    await store.put("tmp/later", "still here", expires_at=datetime.now(UTC) + timedelta(days=1))
    assert await store.get_text("tmp/later") == "still here"

    assert await store.delete("raw/p.bin") is True
    assert await store.delete("raw/p.bin") is False
    assert await store.get("raw/p.bin") is None
    assert await store.get("never/written") is None
    with pytest.raises(BlobKeyError):
        await store.get("../etc/passwd")
    with pytest.raises(TypeError):
        await store.put("x", 123)  # type: ignore[arg-type]


async def test_filesystem_store(tmp_path: Path) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    await _exercise(store)
    files = sorted(
        p.relative_to(tmp_path / "blobs").as_posix() for p in (tmp_path / "blobs").rglob("*") if p.is_file()
    )
    assert "page-text/one.txt.gz" in files and "page-text/one.txt.meta.json" in files
    assert gzip.decompress((tmp_path / "blobs" / "page-text" / "one.txt.gz").read_bytes()) == b"v2"
    assert not any(".tmp-" in f for f in files)


@pytest.mark.db
async def test_postgres_store_with_connection(pg_url: str) -> None:
    async with await AsyncConnection.connect(pg_url) as conn:
        store = PostgresBlobStore(conn)
        await _exercise(store)
        cur = await conn.execute("select content, size_bytes from blob where key = 'page-text/one.txt'")
        content, size = await cur.fetchone()  # type: ignore[misc]
        assert gzip.decompress(bytes(content)) == b"v2" and size == 2
        assert await store.purge_expired() == 1
        for key in ("page-text/one.txt", "tmp/later"):
            assert await store.delete(key)
    with psycopg.connect(pg_url) as sconn:
        assert sconn.execute("select count(*) from blob where key ~ '^(page-text|raw|tmp)/'").fetchone() == (
            0,
        )


@pytest.mark.db
async def test_postgres_store_with_shared_pool(pg_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from bizhack.db import conn as dbconn

    monkeypatch.setattr(dbconn, "_pool", None)
    monkeypatch.setenv("DATABASE_URL", pg_url)
    monkeypatch.setenv("BLOB_STORE", "postgres")
    store: Any = get_blob_store()
    try:
        await store.put("pooltest/a.txt", "pooled")
        assert await store.get_text("pooltest/a.txt") == "pooled"
        assert await store.delete("pooltest/a.txt")
    finally:
        await dbconn.close_pool()
