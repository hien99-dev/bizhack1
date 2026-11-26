"""OpenRouter chat-completions adapter: strict JSON-schema output, pydantic validation, one repair retry."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from bizhack.gateway.adapters.base import AdapterResponse, error_for_status, json_body, send
from bizhack.gateway.types import Capability, SchemaError, TransientError

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MAX_TOKENS = 1024
CHARS_PER_TOKEN = 3.5
REPAIR_PROMPT = (
    "Your previous reply did not match the required JSON schema.\n"
    "Error: {error}\n"
    "Reply again with ONLY the corrected JSON object: no prose, no code fences."
)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)
_BAD_NAME_CHARS = re.compile(r"[^A-Za-z0-9_-]")


@dataclass(frozen=True)
class LLMRequest:
    """An LLM task call. Give exactly one of ``schema_model`` (validated) or ``json_schema`` (parsed only)."""

    messages: Sequence[Mapping[str, Any]]
    schema_model: type[BaseModel] | None = None
    json_schema: Mapping[str, Any] | None = None
    schema_name: str | None = None
    max_tokens: int | None = None

    def __post_init__(self) -> None:
        if (self.schema_model is None) == (self.json_schema is None):
            raise ValueError("LLMRequest needs exactly one of schema_model or json_schema")

    @property
    def name(self) -> str:
        raw = self.schema_name or (self.schema_model.__name__ if self.schema_model else "response")
        return _BAD_NAME_CHARS.sub("_", raw)[:64]

    def schema(self) -> dict[str, Any]:
        if self.schema_model is not None:
            return strict_json_schema(self.schema_model.model_json_schema())
        return dict(self.json_schema or {})

    def parse(self, content: str | None) -> Any:
        """Parse and validate model output; raises ``ValueError`` (incl. pydantic ``ValidationError``)."""
        if not content or not content.strip():
            raise ValueError("empty response content")
        fenced = _FENCE.match(content)
        data = json.loads(fenced.group(1) if fenced else content)
        if self.schema_model is not None:
            return self.schema_model.model_validate(data)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        return data


def strict_json_schema(schema: Mapping[str, Any]) -> dict[str, Any]:
    """Adapt a pydantic JSON schema for ``strict: true``.

    Inlines ``$defs`` refs (recursive models are rejected), closes objects with
    ``additionalProperties: false``, marks every property required and drops ``default``.
    """
    defs: Mapping[str, Any] = schema.get("$defs", {})

    def walk(node: Any, seen: frozenset[str]) -> Any:
        if isinstance(node, list):
            return [walk(n, seen) for n in node]
        if not isinstance(node, Mapping):
            return node
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            name = ref.removeprefix("#/$defs/")
            if name in seen:
                raise ValueError(f"recursive schema via {name!r} is not supported")
            extra = {k: v for k, v in node.items() if k != "$ref"}
            return walk({**defs[name], **extra}, seen | {name})
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key in ("$defs", "default"):
                continue
            if key == "properties":
                out[key] = {prop: walk(sub, seen) for prop, sub in value.items()}
            else:
                out[key] = walk(value, seen)
        if "properties" in out:
            out["additionalProperties"] = False
            out["required"] = list(out["properties"])
        return out

    return walk(schema, frozenset())


class OpenRouterAdapter:
    """Route params: model, price_in/price_out (USD per 1M tokens), max_tokens, temperature,
    provider (OpenRouter provider-routing dict), reasoning (dict) or reasoning_effort."""

    name = "openrouter"
    provider = "openrouter"
    version = "1"
    capability = Capability.LLM

    def __init__(self, client: httpx.AsyncClient, api_key: str, *, base_url: str = DEFAULT_BASE_URL) -> None:
        self._client = client
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def estimate(self, request: LLMRequest, params: Mapping[str, Any]) -> float:
        chars = sum(len(_text(m.get("content"))) for m in request.messages) + len(
            json.dumps(request.schema())
        )
        return _price(chars / CHARS_PER_TOKEN, _max_tokens(request, params), params)

    async def call(self, request: LLMRequest, params: Mapping[str, Any]) -> AdapterResponse:
        messages = [dict(m) for m in request.messages]
        content, cost, tokens = await self._complete(messages, request, params)
        try:
            value = request.parse(content)
        except ValueError as first:
            messages += [
                {"role": "assistant", "content": content or ""},
                {"role": "user", "content": REPAIR_PROMPT.format(error=_describe(first))},
            ]
            content, cost2, tokens2 = await self._complete(messages, request, params)
            cost, tokens = _add(cost, cost2), tokens + tokens2
            try:
                value = request.parse(content)
            except ValueError as second:
                raise SchemaError(
                    f"openrouter {params.get('model')}: invalid output after repair: {_describe(second)}",
                    raw=content,
                    cost_usd=cost,
                ) from second
        return AdapterResponse(value, cost, tokens, "tokens")

    def from_cache(self, data: Any, request: LLMRequest) -> Any:
        return request.schema_model.model_validate(data) if request.schema_model else data

    def build_body(
        self, messages: Sequence[Mapping[str, Any]], request: LLMRequest, params: Mapping[str, Any]
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": params["model"],
            "messages": list(messages),
            "temperature": params.get("temperature", 0),
            "max_tokens": _max_tokens(request, params),
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": request.name, "strict": True, "schema": request.schema()},
            },
            "reasoning": _reasoning(params),
            "usage": {"include": True},
        }
        if params.get("provider"):
            body["provider"] = dict(params["provider"])
        return body

    async def _complete(
        self, messages: list[dict[str, Any]], request: LLMRequest, params: Mapping[str, Any]
    ) -> tuple[str, float | None, int]:
        resp = await send(
            self._client,
            "POST",
            self._url,
            provider=self.provider,
            json=self.build_body(messages, request, params),
            headers=self._headers,
        )
        data = json_body(resp, provider=self.provider)
        if error := data.get("error"):
            raise error_for_status(_int(error.get("code"), 502), f"openrouter: {error.get('message')}")
        choices = data.get("choices") or []
        if not choices:
            raise TransientError("openrouter: response without choices", cost_usd=None)
        choice = choices[0]
        if choice.get("finish_reason") == "error" or choice.get("error"):
            raise TransientError(f"openrouter: upstream error {choice.get('error')}", cost_usd=None)
        usage = data.get("usage") or {}
        tokens = _int(usage.get("prompt_tokens"), 0) + _int(usage.get("completion_tokens"), 0)
        return _text((choice.get("message") or {}).get("content")), _usage_cost(usage, params), tokens


def _max_tokens(request: LLMRequest, params: Mapping[str, Any]) -> int:
    return int(request.max_tokens or params.get("max_tokens") or DEFAULT_MAX_TOKENS)


def _reasoning(params: Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(params.get("reasoning"), Mapping):
        return dict(params["reasoning"])
    if params.get("reasoning_effort"):
        return {"effort": params["reasoning_effort"]}
    return {"enabled": False}


def _price(tokens_in: float, tokens_out: float, params: Mapping[str, Any]) -> float:
    return (
        tokens_in * float(params.get("price_in", 0)) + tokens_out * float(params.get("price_out", 0))
    ) / 1e6


def _usage_cost(usage: Mapping[str, Any], params: Mapping[str, Any]) -> float | None:
    """usage.cost (plus upstream cost for BYOK), else token counts x route prices."""
    if usage.get("cost") is not None:
        total = float(usage["cost"])
        upstream = (usage.get("cost_details") or {}).get("upstream_inference_cost")
        if usage.get("is_byok") and upstream:
            total += float(upstream)
        return total
    if "prompt_tokens" in usage or "completion_tokens" in usage:
        return _price(_int(usage.get("prompt_tokens"), 0), _int(usage.get("completion_tokens"), 0), params)
    return None


def _text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, Mapping))
    return str(content)


def _add(a: float | None, b: float | None) -> float | None:
    return None if a is None and b is None else (a or 0.0) + (b or 0.0)


def _int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _describe(exc: ValueError) -> str:
    if isinstance(exc, ValidationError):
        parts = [f"{'.'.join(str(p) for p in e['loc']) or '<root>'}: {e['msg']}" for e in exc.errors()]
        return "; ".join(parts)[:800]
    return str(exc)[:800]
