"""Deterministic condition prefilter (S6): lexicon hits banded strong / weak / none.

Rule: strong if any STRONG term, or an AUD and an ACT hit within `window_tokens` tokens;
weak if only AUD, only ACT or only WEAK_ONLY hits; none otherwise. A NEG hit cancels every
positive hit it overlaps ('dečji meni' leaves no AUD hit for 'dečji'). NEG hits are reported,
never banded. A WEAK_ONLY hit ('Școala altfel', 'Noaptea Muzeelor') cancels the AUD/ACT/STRONG
hits it overlaps the same way, but itself counts towards 'weak': it can never pair with AUD/ACT
or make the band strong. NEG beats WEAK_ONLY.

Specific beats generic: a positive hit whose matched key fully covers a NEG (or WEAK_ONLY) key and
is longer survives it, and the covered NEG is dropped ('детска игрална зала' = a kids' play room
survives the NEG 'игрална зала' = gambling hall). The seed groups contain no such pairs, so their
behaviour is unchanged.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .align import align_text
from .index import IndexHit, TermIndex
from .model import KINDS, CompiledCondition, CompiledTerm, Kind, compile_condition, load_condition

Band = Literal["strong", "weak", "none"]
_KIND_ORDER = {k: i for i, k in enumerate(KINDS)}


class Hit(BaseModel):
    """A lexicon hit; [start, end) and `text` refer to the ORIGINAL text (whole inflected word)."""

    model_config = ConfigDict(frozen=True)

    term: str
    key: str
    kind: Kind
    start: int
    end: int
    text: str


class MatchResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    band: Band
    hits: list[Hit]
    aud_act_pairs: list[tuple[Hit, Hit]]

    @property
    def positive_hits(self) -> list[Hit]:
        return [h for h in self.hits if h.kind != "neg"]

    def count(self, kind: Kind) -> int:
        return sum(1 for h in self.hits if h.kind == kind)


@dataclass(slots=True)
class _Span:
    start: int  # normalised offsets
    end: int
    term: CompiledTerm
    key_end: int = 0  # end of the matched key itself (before the free suffix)
    tok_start: int = 0
    tok_end: int = 0


def _overlaps(a: _Span, b: _Span) -> bool:
    return a.start < b.end and b.start < a.end


def _covers(p: _Span, s: _Span) -> bool:
    """p's matched key spans s's matched key and is strictly longer (more specific)."""
    return p.start <= s.start and p.key_end >= s.key_end and (p.key_end - p.start) > (s.key_end - s.start)


def _survives(s: _Span, blockers: list[_Span]) -> bool:
    return not any(_overlaps(s, b) and not _covers(s, b) for b in blockers)


def _dedupe(spans: list[_Span]) -> list[_Span]:
    """Per kind, drop hits contained in a longer hit of the same kind ('radionic' in 'radionice')."""
    out: list[_Span] = []
    last: dict[str, _Span] = {}
    for s in sorted(spans, key=lambda s: (s.term.kind, s.start, -s.end, -len(s.term.key))):
        prev = last.get(s.term.kind)
        if prev is not None and prev.start <= s.start and s.end <= prev.end:
            continue
        last[s.term.kind] = s
        out.append(s)
    return out


def _gap(a: _Span, b: _Span) -> int:
    if a.tok_end < b.tok_start:
        return b.tok_start - a.tok_end
    if b.tok_end < a.tok_start:
        return a.tok_start - b.tok_end
    return 0


def _nearest(x: _Span, others: list[_Span], starts: list[int], max_span: int, window: int) -> int | None:
    lo = bisect_left(starts, x.tok_start - window - max_span)
    hi = bisect_right(starts, x.tok_end + window)
    best: int | None = None
    best_key: tuple[int, int] | None = None
    for i in range(lo, hi):
        key = (_gap(x, others[i]), abs(others[i].start - x.start))
        if key[0] <= window and (best_key is None or key < best_key):
            best, best_key = i, key
    return best


def _pairs(auds: list[_Span], acts: list[_Span], window: int) -> list[tuple[int, int]]:
    """(aud, act) index pairs: each hit paired with its nearest partner inside the window."""
    if not auds or not acts:
        return []
    aud_starts = [s.tok_start for s in auds]
    act_starts = [s.tok_start for s in acts]
    aud_span = max(s.tok_end - s.tok_start for s in auds)
    act_span = max(s.tok_end - s.tok_start for s in acts)
    found: set[tuple[int, int]] = set()
    for i, a in enumerate(auds):
        j = _nearest(a, acts, act_starts, act_span, window)
        if j is not None:
            found.add((i, j))
    for j, b in enumerate(acts):
        i = _nearest(b, auds, aud_starts, aud_span, window)
        if i is not None:
            found.add((i, j))
    return sorted(found)


class ConditionMatcher:
    """Aho-Corasick matcher over normalised text for one compiled condition."""

    def __init__(self, compiled: CompiledCondition) -> None:
        self.compiled = compiled
        self._index: TermIndex[CompiledTerm] = TermIndex((t.key, t, t.whole_word) for t in compiled.terms)

    @classmethod
    def from_file(
        cls, path: str | Path, *, groups: list[str] | None = None, country: str | None = None
    ) -> ConditionMatcher:
        return cls(compile_condition(load_condition(path), groups=groups, country=country))

    def match(self, text: str) -> MatchResult:
        aligned = align_text(text)
        norm = aligned.text
        raw: list[IndexHit[CompiledTerm]] = self._index.scan(norm)
        if not raw:
            return MatchResult(band="none", hits=[], aud_act_pairs=[])

        all_spans = [_Span(h.start, h.end, h.payload, h.key_end) for h in raw]
        neg = [s for s in all_spans if s.term.kind == "neg"]
        weak = [s for s in all_spans if s.term.kind == "weak_only" and _survives(s, neg)]
        pos = [
            s
            for s in all_spans
            if s.term.kind not in ("neg", "weak_only") and _survives(s, neg) and _survives(s, weak)
        ]
        kept = pos + weak
        neg = [n for n in neg if not any(_covers(p, n) and _overlaps(p, n) for p in kept)]
        spans = _dedupe(pos) + _dedupe(weak) + _dedupe(neg)

        spaces = [i for i, c in enumerate(norm) if c == " "]
        for s in spans:
            s.tok_start = bisect_left(spaces, s.start)
            s.tok_end = bisect_left(spaces, s.end - 1)
        spans.sort(key=lambda s: (s.start, s.end, _KIND_ORDER[s.term.kind]))

        hits: dict[int, Hit] = {}
        for s in spans:
            o_start, o_end = aligned.to_original(s.start, s.end)
            hits[id(s)] = Hit(
                term=s.term.term, key=s.term.key, kind=s.term.kind, start=o_start, end=o_end,
                text=text[o_start:o_end],
            )  # fmt: skip

        auds = [s for s in spans if s.term.kind == "aud"]
        acts = [s for s in spans if s.term.kind == "act"]
        pairs = [
            (hits[id(auds[i])], hits[id(acts[j])]) for i, j in _pairs(auds, acts, self.compiled.window_tokens)
        ]
        has_strong = any(s.term.kind == "strong" for s in spans)
        if has_strong or pairs:
            band: Band = "strong"
        elif auds or acts or any(s.term.kind == "weak_only" for s in spans):
            band = "weak"
        else:
            band = "none"
        return MatchResult(band=band, hits=[hits[id(s)] for s in spans], aud_act_pairs=pairs)
