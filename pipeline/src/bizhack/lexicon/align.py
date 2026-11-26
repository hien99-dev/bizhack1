"""Match keys and an offset-preserving version of normalise_for_match.

`align_text` produces exactly the string `normalise_for_match` produces (tests keep them in
sync), plus, for every output character, the span of the original text it came from. Matching
runs on the normalised string; hits are mapped back to original offsets for snippets/quotes.

Mixed-script tokens: normalise_for_match repairs Latin/Greek homoglyphs inside Greek words
('KΔΑΠ' typed with a Latin K -> 'κδαπ'), which depends on neighbouring letters. align_text applies
the same repair to the whole text first; the repair maps every code point to exactly one code
point, so offsets into the repaired text are offsets into the original.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import regex

from bizhack.normalise.homoglyphs import repair_homoglyphs
from bizhack.normalise.text import DjMode, fold_ascii, normalise_for_match

# Same rules as bizhack.normalise.text.normalise_for_match (equality is asserted in tests).
_INTRA_RE = regex.compile(r"(?<=[\p{L}\p{N}])[-'\u2010\u2011`](?=[\p{L}\p{N}])")
_NONWORD_RE = regex.compile(r"[^\p{L}\p{N}]+")
# ASCII runs fold 1:1 (lower-case only) unless the last char carries a combining mark
# (g + U+0301 = ǵ -> 'gj'); everything else is folded one grapheme cluster at a time.
_UNIT_RE = regex.compile(r"[\x00-\x7f]+(?![\p{M}\p{GCB=Extend}\p{GCB=SpacingMark}\p{GCB=ZWJ}])|\X")
DJ_MODES: tuple[DjMode, ...] = ("dj", "d")


def _fix_sigma(s: str) -> str:
    # str.lower() is context-sensitive only for Greek final sigma; fold it so per-cluster
    # lowering and whole-string lowering agree.
    return s.replace("ς", "σ")


def match_key(text: str, *, dj_mode: DjMode = "dj") -> str:
    """The key every lexicon term and document is compared on (normalise_for_match + sigma fold)."""
    return _fix_sigma(normalise_for_match(text, dj_mode=dj_mode))


@lru_cache(maxsize=16384)
def _fold_unit(unit: str, dj_mode: DjMode) -> str:
    return fold_ascii(unit, dj_mode=dj_mode).lower()


@dataclass(frozen=True, slots=True)
class AlignedText:
    """Normalised text plus, per normalised char, the [start, end) span in the original."""

    text: str
    starts: tuple[int, ...]
    ends: tuple[int, ...]

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Original [start, end) covering normalised [start, end) (end exclusive, end > start)."""
        return self.starts[start], self.ends[end - 1]


def align_text(text: str, *, dj_mode: DjMode = "dj") -> AlignedText:
    """normalise_for_match(text) with an offset map back to `text`."""
    repaired = repair_homoglyphs(text)
    if len(repaired) == len(text):  # always true (length-preserving); guard keeps offsets honest
        text = repaired
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    for m in _UNIT_RE.finditer(text):
        unit, pos = m.group(), m.start()
        if unit.isascii():
            chars.extend(unit.lower())
            starts.extend(range(pos, pos + len(unit)))
            ends.extend(range(pos + 1, pos + len(unit) + 1))
        else:
            out = _fold_unit(unit, dj_mode)
            chars.extend(out)
            starts.extend([pos] * len(out))
            ends.extend([m.end()] * len(out))
    s = _fix_sigma("".join(chars))

    # 1) drop intra-word hyphens/apostrophes (lookarounds see the un-modified string, as in .sub)
    drop = {m.start() for m in _INTRA_RE.finditer(s)}
    if drop:
        keep = [i for i in range(len(s)) if i not in drop]
        s = "".join(s[i] for i in keep)
        starts = [starts[i] for i in keep]
        ends = [ends[i] for i in keep]

    # 2) every non-word run -> one space spanning the whole run; then strip
    out_c: list[str] = []
    out_s: list[int] = []
    out_e: list[int] = []
    pos = 0
    for m in _NONWORD_RE.finditer(s):
        out_c.append(s[pos : m.start()])
        out_s.extend(starts[pos : m.start()])
        out_e.extend(ends[pos : m.start()])
        out_c.append(" ")
        out_s.append(starts[m.start()])
        out_e.append(ends[m.end() - 1])
        pos = m.end()
    out_c.append(s[pos:])
    out_s.extend(starts[pos:])
    out_e.extend(ends[pos:])
    norm = "".join(out_c)

    lo, hi = 0, len(norm)
    if norm.startswith(" "):
        lo = 1
    if hi > lo and norm.endswith(" "):
        hi -= 1
    return AlignedText(norm[lo:hi], tuple(out_s[lo:hi]), tuple(out_e[lo:hi]))
