"""FilesystemBlobStore: ``<root>/<key>.gz`` (gzip) plus ``<root>/<key>.meta.json`` (metadata)."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from bizhack.storage.base import (
    BlobInfo,
    compress,
    decompress,
    sha256_hex,
    to_bytes,
    validate_key,
)


class FilesystemBlobStore:
    """Local directory backend (single host; writes are atomic via rename)."""

    backend = "filesystem"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    def _paths(self, key: str) -> tuple[Path, Path]:
        validate_key(key)
        data = (self.root / f"{key}.gz").resolve()
        if self.root not in data.parents:
            raise ValueError(f"blob key escapes the store root: {key!r}")
        return data, data.with_name(data.name[: -len(".gz")] + ".meta.json")

    async def put(
        self,
        key: str,
        data: bytes | str,
        *,
        content_type: str | None = None,
        expires_at: datetime | None = None,
    ) -> BlobInfo:
        raw, default_type = to_bytes(data)
        info = BlobInfo(
            key=key,
            size_bytes=len(raw),
            sha256=sha256_hex(raw),
            content_type=content_type or default_type or "application/octet-stream",
            created_at=datetime.now(UTC),
            expires_at=expires_at,
        )
        data_path, meta_path = self._paths(key)
        await asyncio.to_thread(self._write, data_path, meta_path, compress(raw), info)
        return info

    @staticmethod
    def _write(data_path: Path, meta_path: Path, payload: bytes, info: BlobInfo) -> None:
        data_path.parent.mkdir(parents=True, exist_ok=True)
        meta = {
            "key": info.key,
            "size_bytes": info.size_bytes,
            "sha256": info.sha256,
            "content_type": info.content_type,
            "created_at": info.created_at.isoformat() if info.created_at else None,
            "expires_at": info.expires_at.isoformat() if info.expires_at else None,
        }
        for path, content in ((data_path, payload), (meta_path, json.dumps(meta).encode("utf-8"))):
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(content)
                os.replace(tmp, path)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise

    def _read_info(self, key: str) -> BlobInfo | None:
        data_path, meta_path = self._paths(key)
        if not data_path.is_file():
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        expires = meta.get("expires_at")
        created = meta.get("created_at")
        info = BlobInfo(
            key=key,
            size_bytes=int(meta.get("size_bytes", -1)),
            sha256=str(meta.get("sha256", "")),
            content_type=str(meta.get("content_type", "application/octet-stream")),
            created_at=datetime.fromisoformat(created) if created else None,
            expires_at=datetime.fromisoformat(expires) if expires else None,
        )
        if info.expires_at is not None and info.expires_at <= datetime.now(UTC):
            return None
        return info

    async def info(self, key: str) -> BlobInfo | None:
        return await asyncio.to_thread(self._read_info, key)

    async def exists(self, key: str) -> bool:
        return await self.info(key) is not None

    async def get(self, key: str) -> bytes | None:
        def _get() -> bytes | None:
            if self._read_info(key) is None:
                return None
            try:
                return decompress(self._paths(key)[0].read_bytes())
            except FileNotFoundError:
                return None

        return await asyncio.to_thread(_get)

    async def get_text(self, key: str) -> str | None:
        data = await self.get(key)
        return data.decode("utf-8") if data is not None else None

    async def delete(self, key: str) -> bool:
        def _delete() -> bool:
            data_path, meta_path = self._paths(key)
            existed = data_path.is_file()
            data_path.unlink(missing_ok=True)
            meta_path.unlink(missing_ok=True)
            return existed

        return await asyncio.to_thread(_delete)
