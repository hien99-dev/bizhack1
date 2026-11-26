"""Versioned prompt files (prompts/<name>.md) -> chat messages.

File layout: an optional front-matter block (``---`` ... ``---``, YAML: ``version``,
``description``), then sections opened by ``<!-- role:system -->``, ``<!-- role:user -->`` or
``<!-- role:assistant -->`` markers (few-shot examples are user/assistant pairs). ``{{name}}``
placeholders are filled at render time; an unknown or missing placeholder is an error, so a prompt
edit can never silently ship an empty slot.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import yaml

_ROLE_RE = re.compile(r"^<!--\s*role:(system|user|assistant)\b[^>]*-->\s*$", re.M)
_SLOT_RE = re.compile(r"\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}")
_FRONT_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)


def default_prompts_dir() -> Path:
    """$BIZHACK_PROMPTS_DIR, else the repo's top-level prompts/ directory."""
    env = os.environ.get("BIZHACK_PROMPTS_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[4] / "prompts"


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    version: str
    messages: tuple[tuple[str, str], ...]  # (role, template text)
    meta: Mapping[str, Any]
    sha256: str

    @property
    def slots(self) -> set[str]:
        return {m.group(1) for _, text in self.messages for m in _SLOT_RE.finditer(text)}

    def render(self, **values: Any) -> list[dict[str, str]]:
        missing = self.slots - set(values)
        if missing:
            raise KeyError(f"prompt {self.name}: missing values for {sorted(missing)}")
        unknown = set(values) - self.slots
        if unknown:
            raise KeyError(f"prompt {self.name}: unknown placeholders {sorted(unknown)}")
        out = []
        for role, text in self.messages:
            body = _SLOT_RE.sub(lambda m: str(values[m.group(1)]), text)
            out.append({"role": role, "content": body.strip()})
        return out


def parse_prompt(text: str, name: str) -> PromptTemplate:
    meta: dict[str, Any] = {}
    body = text
    front = _FRONT_RE.match(text)
    if front:
        meta = yaml.safe_load(front.group(1)) or {}
        body = text[front.end() :]
    markers = list(_ROLE_RE.finditer(body))
    if not markers:
        raise ValueError(f"prompt {name}: no <!-- role:... --> sections")
    messages: list[tuple[str, str]] = []
    for i, m in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else len(body)
        content = body[m.end() : end].strip()
        if content:
            messages.append((m.group(1), content))
    if messages[0][0] != "system":
        raise ValueError(f"prompt {name}: the first section must be role:system")
    if messages[-1][0] != "user":
        raise ValueError(f"prompt {name}: the last section must be role:user")
    return PromptTemplate(
        name=name,
        version=str(meta.get("version") or name),
        messages=tuple(messages),
        meta=meta,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


@cache
def _load(path: Path) -> PromptTemplate:
    return parse_prompt(path.read_text(encoding="utf-8"), path.stem)


def load_prompt(name: str, *, prompts_dir: str | Path | None = None) -> PromptTemplate:
    """Load prompts/<name>.md (cached per path)."""
    base = Path(prompts_dir) if prompts_dir else default_prompts_dir()
    return _load((base / f"{name}.md").resolve())
