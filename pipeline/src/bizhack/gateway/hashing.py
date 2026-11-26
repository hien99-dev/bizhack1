"""Deterministic JSON canonicalisation and sha256 keys for caching and the ledger."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel


def to_jsonable(obj: Any) -> Any:
    """Convert requests/values (pydantic, dataclasses, enums, UUIDs...) to plain JSON data."""
    if isinstance(obj, BaseModel):
        return obj.model_dump(mode="json")
    if isinstance(obj, type) and issubclass(obj, BaseModel):
        return {"$pydantic": obj.__name__, "schema": obj.model_json_schema()}
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_jsonable(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Enum):
        return to_jsonable(obj.value)
    if obj is None or isinstance(obj, str | int | float | bool):
        return obj
    if isinstance(obj, Mapping):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, set | frozenset):
        return sorted((to_jsonable(v) for v in obj), key=canonical_json)
    if isinstance(obj, list | tuple):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, datetime | date):
        return obj.isoformat()
    if isinstance(obj, UUID | Decimal):
        return str(obj)
    raise TypeError(f"cannot canonicalise {type(obj).__name__}")


def canonical_json(obj: Any) -> str:
    """Stable JSON text: sorted keys, compact separators, UTF-8 preserved."""
    return json.dumps(to_jsonable(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def request_hash(request: Any) -> str:
    """Hash of the request alone (groups all attempts of one logical call)."""
    return sha256_hex(canonical_json(request))


def cache_key(adapter: str, params: Mapping[str, Any], request: Any) -> str:
    """sha256(adapter | params | request) as specified for llm_cache/serp_cache."""
    return sha256_hex(adapter, canonical_json(params), canonical_json(request))
