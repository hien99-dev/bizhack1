"""Evidence bundle: merged ±window snippets snapped to whitespace, priority under a char cap."""

from __future__ import annotations

import math
from functools import cache

from bizhack.lexicon import (
    ConditionMatcher,
    build_evidence_bundle,
    compile_condition,
    default_lexicon_dir,
    load_condition,
)


@cache
def _matcher() -> ConditionMatcher:
    cond = load_condition(default_lexicon_dir() / "conditions" / "kids_family_events.yaml")
    return ConditionMatcher(compile_condition(cond, country="RS"))


FILLER = "Lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor. "


def test_close_hits_merge_far_hits_split() -> None:
    text = (
        FILLER * 3 + "Radionice za decu svake subote." + FILLER * 20 + "Upis dece u septembru." + FILLER * 3
    )
    r = _matcher().match(text)
    b = build_evidence_bundle(text, r, window=100)
    assert len(b.snippets) == 2
    first, second = b.snippets
    assert "Radionice za decu" in first.text and "strong" in first.kinds
    assert "Upis dece" in second.text
    assert first.end < second.start


def test_snippets_snap_to_whitespace() -> None:
    text = FILLER * 10 + "Predstava za decu u nedelju." + FILLER * 10
    r = _matcher().match(text)
    b = build_evidence_bundle(text, r, window=150)
    (snip,) = b.snippets
    assert snip.start == 0 or text[snip.start - 1].isspace()
    assert snip.end == len(text) or text[snip.end].isspace()
    assert snip.text == " ".join(text[snip.start : snip.end].split())
    assert len(snip.text) <= 2 * 150 + len("Predstava za decu")


def test_token_estimate_and_headings() -> None:
    text = "Dečji program\nRadionice za decu svake subote u 10h."
    r = _matcher().match(text)
    b = build_evidence_bundle(text, r, headings=["  Program  ", "PROGRAM", "Kontakt", ""])
    assert b.headings == ["Program", "Kontakt"]
    assert b.char_count == sum(len(s.text) for s in b.snippets) + len("Program") + len("Kontakt")
    assert b.token_est == math.ceil(b.char_count / 4)
    assert b.snippets[0].text.startswith("Dečji program\nRadionice")


def test_max_chars_keeps_strongest_first() -> None:
    weak = "Upis u toku. "
    strong = "Program za decu i porodične radionice svake subote. "
    text = weak + FILLER * 30 + strong + FILLER * 30 + weak
    r = _matcher().match(text)
    full = build_evidence_bundle(text, r, window=200)
    assert len(full.snippets) == 3 and not full.truncated
    capped = build_evidence_bundle(text, r, window=200, max_chars=500)
    assert capped.truncated
    assert capped.char_count <= 500
    assert any("Program za decu" in s.text for s in capped.snippets)


def test_neg_hits_excluded_unless_requested() -> None:
    text = "Restoran sa terasom i dečji meni."
    r = _matcher().match(text)
    assert build_evidence_bundle(text, r).snippets == []
    assert len(build_evidence_bundle(text, r, include_neg=True).snippets) == 1


def test_cyrillic_snippet_offsets() -> None:
    text = "Добродошли! " * 50 + "Креативне радионице за децу сваке суботе." + " Крај." * 50
    r = _matcher().match(text)
    (snip,) = build_evidence_bundle(text, r, window=60).snippets
    assert "радионице за децу" in snip.text
    assert text[snip.start : snip.end].split() == snip.text.split()


def test_dense_page_clip_uses_full_budget() -> None:
    text = "Kreativne radionice za decu, čas priče i program za porodice. " * 400
    r = _matcher().match(text)
    b = build_evidence_bundle(text, r, max_chars=3000)
    (snip,) = b.snippets
    assert b.truncated
    assert 0.9 * 3000 <= b.char_count <= 3000
    assert "strong" in snip.kinds
