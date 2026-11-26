"""Evidence bundle for the LLM (S6): ±window snippets around hits plus headings, char-capped."""

from __future__ import annotations

import math
import re

from pydantic import BaseModel, ConfigDict

from .align import match_key
from .matcher import Hit, MatchResult

_HSPACE_RE = re.compile(r"[^\S\n]+")
_NL_RE = re.compile(r"\s*\n\s*")
_MIN_CLIP = 200  # below this many remaining chars a clipped snippet is not worth sending


class Snippet(BaseModel):
    """[start, end) in the original text; `text` is that slice with whitespace collapsed."""

    model_config = ConfigDict(frozen=True)

    start: int
    end: int
    text: str
    kinds: list[str]


class EvidenceBundle(BaseModel):
    model_config = ConfigDict(frozen=True)

    snippets: list[Snippet]
    headings: list[str]
    char_count: int
    token_est: int
    truncated: bool


def _collapse(s: str) -> str:
    return _NL_RE.sub("\n", _HSPACE_RE.sub(" ", s)).strip()


def _snap(text: str, start: int, end: int, keep_start: int, keep_end: int) -> tuple[int, int]:
    """Shrink [start, end) to whitespace boundaries without cutting into [keep_start, keep_end)."""
    if start > 0 and not text[start - 1].isspace():
        m = re.search(r"\s", text[start:keep_start])
        if m:
            start += m.end()
    if end < len(text) and not text[end].isspace():
        i = max(text.rfind(c, keep_end, end) for c in " \n\t\r")
        if i >= 0:
            end = i
    while start < keep_start and text[start].isspace():
        start += 1
    while end > keep_end and text[end - 1].isspace():
        end -= 1
    return start, end


def _priority(hits: list[Hit], paired: set[Hit]) -> int:
    kinds = {h.kind for h in hits}
    if "strong" in kinds:
        return 3
    if any(h in paired for h in hits) or {"aud", "act"} <= kinds:
        return 2
    return 1


def _clean_headings(headings: list[str] | None, budget: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    used = 0
    for h in headings or []:
        h = " ".join(h.split())
        key = match_key(h)
        if not key or key in seen:
            continue
        if used + len(h) > budget:
            break
        seen.add(key)
        out.append(h)
        used += len(h)
    return out


def build_evidence_bundle(
    text: str,
    match_result: MatchResult,
    *,
    window: int = 400,
    max_chars: int = 12000,
    headings: list[str] | None = None,
    include_neg: bool = False,
) -> EvidenceBundle:
    """Merge ±`window`-char windows around hits into snippets, snapped to whitespace.

    Headings (deduped) come first and may use up to a quarter of `max_chars`. Snippets are then
    admitted by priority (STRONG > AUD+ACT pair > single hit) until `max_chars`; one that does not
    fit is clipped around its best hit. Output snippets are in document order. token_est = chars/4.
    """
    hits = [h for h in match_result.hits if include_neg or h.kind != "neg"]
    paired = {h for pair in match_result.aud_act_pairs for h in pair}
    heads = _clean_headings(headings, max_chars // 4)
    budget = max_chars - sum(len(h) for h in heads)

    windows: list[tuple[int, int, list[Hit]]] = []
    for h in sorted(hits, key=lambda h: h.start):
        s, e = _snap(text, max(0, h.start - window), min(len(text), h.end + window), h.start, h.end)
        # overlapping (empty slice) or separated only by whitespace -> merge
        if windows and not text[windows[-1][1] : s].strip():
            ps, pe, phits = windows[-1]
            windows[-1] = (ps, max(pe, e), [*phits, h])
        else:
            windows.append((s, e, [h]))

    order = sorted(range(len(windows)), key=lambda i: (-_priority(windows[i][2], paired), windows[i][0]))
    chosen: list[Snippet] = []
    truncated = False
    for i in order:
        s, e, whits = windows[i]
        snippet_text = _collapse(text[s:e])
        if len(snippet_text) > budget:
            truncated = True
            if budget < _MIN_CLIP:
                continue
            # centre on the best hit, then slide so the clip uses the whole remaining budget
            anchor = min(whits, key=lambda h: (h.kind != "strong", h not in paired, h.start))
            half = max(0, (budget - (anchor.end - anchor.start)) // 2)
            ce = min(e, max(s, anchor.start - half) + budget)
            cs = max(s, ce - budget)
            cs, ce = _snap(text, cs, ce, anchor.start, anchor.end)
            s, e, snippet_text = cs, ce, _collapse(text[cs:ce])
            whits = [h for h in whits if h.start >= cs and h.end <= ce]
            if len(snippet_text) > budget:
                continue
        budget -= len(snippet_text)
        chosen.append(Snippet(start=s, end=e, text=snippet_text, kinds=sorted({h.kind for h in whits})))

    chosen.sort(key=lambda sn: sn.start)
    chars = sum(len(sn.text) for sn in chosen) + sum(len(h) for h in heads)
    return EvidenceBundle(
        snippets=chosen, headings=heads, char_count=chars, token_est=math.ceil(chars / 4), truncated=truncated
    )
