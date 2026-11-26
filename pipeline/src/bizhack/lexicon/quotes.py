"""Deterministic verification of LLM evidence quotes against the source text (S7).

Both sides go through the same transliterate-and-fold key, so a Cyrillic quote verifies
against a Latin page (and vice versa) and diacritic-less quotes match. Exact substring => 100,
otherwise rapidfuzz partial_ratio. Short quotes (< min_fuzzy_len) must match whole tokens exactly
('dan' does not verify inside 'rodjendan'). Ellipses split a quote into parts that must each verify.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from rapidfuzz import fuzz

from bizhack.normalise.text import DjMode

from .align import DJ_MODES, match_key

_ELLIPSIS_RE = re.compile(r"\[\s*(?:\.{3}|…)\s*\]|\(\s*(?:\.{3}|…)\s*\)|\.{3,}|…")


def _part_score(
    part: str, sources: dict[DjMode, str], min_fuzzy_len: int, threshold: float
) -> tuple[bool, float]:
    ok, best = False, 0.0
    for mode, source in sources.items():
        key = match_key(part, dj_mode=mode)
        # normalised text is single-space separated, so space padding gives a whole-token check
        if (f" {key} " in f" {source} ") if len(key) < min_fuzzy_len else (key in source):
            return True, 100.0
        # partial_ratio aligns the SHORTER string: a quote longer than the source must match whole
        score = fuzz.partial_ratio(key, source) if len(key) <= len(source) else fuzz.ratio(key, source)
        ok = ok or (len(key) >= min_fuzzy_len and score >= threshold)  # short quotes: exact only
        best = max(best, score)
    return ok, best


def verify_quotes(
    quotes: Sequence[str], source_text: str, threshold: float = 90, *, min_fuzzy_len: int = 12
) -> list[tuple[bool, float]]:
    """verify_quote for many quotes, normalising the source once."""
    sources = {mode: match_key(source_text, dj_mode=mode) for mode in DJ_MODES}
    out: list[tuple[bool, float]] = []
    for quote in quotes:
        parts = [p for p in _ELLIPSIS_RE.split(quote or "") if match_key(p)]
        if not parts:
            out.append((False, 0.0))
            continue
        results = [_part_score(p, sources, min_fuzzy_len, threshold) for p in parts]
        out.append((all(ok for ok, _ in results), min(score for _, score in results)))
    return out


def verify_quote(
    quote: str, source_text: str, threshold: float = 90, *, min_fuzzy_len: int = 12
) -> tuple[bool, float]:
    """(ok, score 0-100). Normalised quotes shorter than `min_fuzzy_len` must match exactly."""
    return verify_quotes([quote], source_text, threshold, min_fuzzy_len=min_fuzzy_len)[0]
