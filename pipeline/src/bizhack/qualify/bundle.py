"""S6 prefilter + evidence bundle (pure).

Every source (page text, JSON-LD events, IG bio/captions) runs through the campaign's
ConditionMatcher. The org band is the best source band (strong > weak > none). The bundle sent to
the LLM is an org header plus, per source with hits, its headings and the ±400-char snippets around
the hits (short sources whole), within ~3k tokens. `evidence_hash` identifies the exact bundle, so a
verdict is reused only for identical evidence (verdict natural key).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from bizhack.crawl.extract import JsonLdEvent, headings_from_markdown
from bizhack.lexicon import Band, ConditionMatcher, MatchResult, build_evidence_bundle

DEFAULT_MAX_CHARS = 12_000  # ~3k tokens (chars / 4)
PER_SOURCE_MAX_CHARS = 5_000
WHOLE_SOURCE_CHARS = 1_500
_BAND_RANK: dict[str, int] = {"strong": 2, "weak": 1, "none": 0}
_KIND_RANK = {"events": 0, "event": 0, "home": 1, "about": 2, "ig": 3, "other": 4, "team": 5, "contact": 6}


@dataclass(frozen=True)
class Source:
    """One text the verdict may quote. `channel` is the evidence.channel value."""

    url: str
    text: str
    channel: str = "web"  # web | ig | fb | event | registry
    kind: str = "other"
    page_id: UUID | None = None
    headings: tuple[str, ...] = ()
    posted: date | None = None  # social posts: publication date (shown to the LLM, not quoted)

    def all_headings(self) -> list[str]:
        return list(self.headings) or headings_from_markdown(self.text)


@dataclass(frozen=True)
class OrgContext:
    org_id: UUID
    name: str
    country: str
    name_latn: str | None = None
    icp: str | None = None
    icp_label: str | None = None
    category: str | None = None
    city: str | None = None
    website: str | None = None
    has_social: bool = False

    def header(self) -> str:
        name = (
            self.name
            if not self.name_latn or self.name_latn == self.name
            else f"{self.name} ({self.name_latn})"
        )
        parts = [f"ORGANISATION: {name}"]
        if self.icp or self.icp_label:
            parts.append(f"type: {self.icp_label or self.icp}")
        for label, value in (("category", self.category), ("city", self.city), ("website", self.website)):
            if value:
                parts.append(f"{label}: {value}")
        parts.append(f"country: {self.country}")
        return " | ".join(parts)


@dataclass(frozen=True)
class SourceMatch:
    source: Source
    result: MatchResult

    @property
    def band(self) -> Band:
        return self.result.band


@dataclass(frozen=True)
class Bundle:
    text: str
    band: Band
    sources: tuple[Source, ...]  # the sources shown to the LLM, in prompt order
    matches: tuple[SourceMatch, ...] = field(default=())
    evidence_hash: str = ""
    token_est: int = 0
    terms: tuple[str, ...] = ()


class PrefilterSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    band: Band
    sources: list[tuple[str, str, int]]  # (url, band, positive hits)
    terms: list[str]


def events_source(page_url: str, events: Sequence[JsonLdEvent], page_id: UUID | None = None) -> Source | None:
    """JSON-LD events of a page as one quotable source (one rendered line per event)."""
    if not events:
        return None
    text = "\n".join(e.render() for e in events)
    return Source(url=page_url, text=text, channel="event", kind="events", page_id=page_id)


def org_band(matches: Sequence[SourceMatch]) -> Band:
    bands = {m.band for m in matches}
    return "strong" if "strong" in bands else "weak" if "weak" in bands else "none"


def prefilter(sources: Sequence[Source], matcher: ConditionMatcher) -> list[SourceMatch]:
    return [SourceMatch(s, matcher.match(s.text)) for s in sources if s.text and s.text.strip()]


def summarize(matches: Sequence[SourceMatch]) -> PrefilterSummary:
    terms = sorted({h.term for m in matches for h in m.result.positive_hits})
    return PrefilterSummary(
        band=org_band(matches),
        sources=[(m.source.url, m.band, len(m.result.positive_hits)) for m in matches],
        terms=terms[:50],
    )


def _order(m: SourceMatch) -> tuple[int, int, int]:
    return (-_BAND_RANK[m.band], _KIND_RANK.get(m.source.kind, 4), -len(m.result.positive_hits))


def build_bundle(
    org: OrgContext,
    matches: Sequence[SourceMatch],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    per_source_max: int = PER_SOURCE_MAX_CHARS,
) -> Bundle:
    """Org header + per-source sections for every source with a positive hit, best first."""
    header = org.header()
    budget = max_chars - len(header)
    sections: list[str] = []
    used: list[Source] = []
    for m in sorted((m for m in matches if m.result.positive_hits), key=_order):
        if budget < 300:
            break
        src = m.source
        when = f", posted {src.posted.isoformat()}" if src.posted else ""
        label = f"=== SOURCE {len(used) + 1}: {src.url} ({src.channel}, {src.kind}{when}) ==="
        room = min(per_source_max, budget - len(label) - 2)
        if len(src.text) <= min(WHOLE_SOURCE_CHARS, room):
            body = src.text.strip()
        else:
            eb = build_evidence_bundle(src.text, m.result, max_chars=room, headings=src.all_headings())
            heads = "\n".join(f"# {h}" for h in eb.headings)
            snippets = "\n[...]\n".join(sn.text for sn in eb.snippets)
            body = "\n".join(x for x in (heads, snippets) if x)
        if not body:
            continue
        section = f"{label}\n{body}"
        sections.append(section)
        used.append(src)
        budget -= len(section) + 2
    text = "\n\n".join([header, *sections])
    summary = summarize(matches)
    return Bundle(
        text=text,
        band=summary.band,
        sources=tuple(used),
        matches=tuple(matches),
        evidence_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        token_est=(len(text) + 3) // 4,
        terms=tuple(summary.terms),
    )
