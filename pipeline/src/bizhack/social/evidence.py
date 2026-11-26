"""Social text for qualification (S7) and people extraction (S9): verbatim blocks with source URLs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from bizhack.gateway.adapters.instagram import IgProfile, map_ig_item

BlockKind = Literal["bio", "post"]
DEFAULT_MAX_POSTS = 12
DEFAULT_MAX_CHARS = 1500


@dataclass(frozen=True, slots=True)
class SocialTextBlock:
    """One verbatim text (bio or post caption). ``text`` is exactly what the org published, so
    quotes can be checked with bizhack.lexicon.verify_quote; ``title`` and ``alt`` (Instagram's
    automatic image description) are context only, never quotable evidence."""

    kind: BlockKind
    platform: str
    handle: str
    url: str
    text: str
    posted_at: datetime | None = None
    title: str | None = None
    alt: str | None = None


@dataclass(frozen=True)
class SocialText:
    org_id: UUID | None
    blocks: list[SocialTextBlock] = field(default_factory=list)
    match_score: float | None = None

    @property
    def empty(self) -> bool:
        return not self.blocks

    @property
    def urls(self) -> list[str]:
        return list(dict.fromkeys(b.url for b in self.blocks))

    @property
    def text(self) -> str:
        """All blocks as one prompt-ready text with a source header per block."""
        parts = []
        for b in self.blocks:
            when = f" {b.posted_at.date().isoformat()}" if b.posted_at else ""
            head = f"[{b.platform} {b.kind}{when}] {b.url}"
            if b.title:
                head += f"\n{b.title}"
            parts.append(f"{head}\n{b.text}")
        return "\n\n".join(parts)


def _clip(text: str, max_chars: int) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    cut = text.rfind(" ", 0, max_chars)
    return text[: cut if cut > max_chars // 2 else max_chars].rstrip()


def build_social_evidence(
    profile: IgProfile | Mapping[str, Any],
    *,
    max_posts: int = DEFAULT_MAX_POSTS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[SocialTextBlock]:
    """Bio + latest captions (newest first) of an Instagram profile as text blocks.

    Accepts an IgProfile or a raw actor dataset item. Empty captions are skipped; captions are
    clipped at a word boundary to ``max_chars`` (a prefix stays a verbatim quote). Not-found or
    private profiles give only what they carry (usually nothing).
    """
    prof = profile if isinstance(profile, IgProfile) else map_ig_item(profile)
    if prof is None or not prof.found:
        return []
    title = " · ".join(x for x in (f"@{prof.username}", prof.full_name, prof.category) if x)
    blocks: list[SocialTextBlock] = []
    if prof.biography.strip():
        blocks.append(
            SocialTextBlock(
                "bio",
                "instagram",
                prof.username,
                prof.profile_url,
                _clip(prof.biography, max_chars),
                None,
                title,
            )
        )
    posts = sorted(
        (p for p in prof.latest_posts if p.caption.strip()),
        key=lambda p: p.posted_at.timestamp() if p.posted_at else 0.0,
        reverse=True,
    )
    for post in posts[:max_posts]:
        blocks.append(
            SocialTextBlock(
                "post",
                "instagram",
                prof.username,
                post.url or prof.profile_url,
                _clip(post.caption, max_chars),
                post.posted_at,
                title,
                post.alt,
            )
        )
    return blocks


def blocks_text(blocks: Sequence[SocialTextBlock]) -> str:
    return SocialText(None, list(blocks)).text
