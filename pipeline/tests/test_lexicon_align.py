"""align_text must reproduce normalise_for_match exactly and map offsets back to the original."""

from __future__ import annotations

import unicodedata

import pytest

from bizhack.lexicon.align import align_text, match_key
from bizhack.normalise.text import normalise_for_match

CORPUS = [
    "",
    "   ",
    "Креативне радионице за децу сваке суботе",
    "Program za djecu i obitelji, radionice",
    "ЉУБОВ и ЊЕГОШ, ЏЕП — Ђорђе Ћирић-Шапић",
    "ĐORĐE Đorđević, rođendaonica „Bubamara“",
    "o-nama / O’Brien / it's 5-12 god. (uzrast)",
    "radi­onice​ za decu",
    "Ѓорѓи Ќосе: работилници за деца, настани!",
    "fëmijë, Përralla për të vegjlit; çka?",
    "ǵorgi ë Đ́",  # combining marks after ASCII and non-ASCII letters
    unicodedata.normalize("NFD", "Dečji program — čas priče, Žabljak"),
    "ﬁlm ½ ＦＵＬＬ ｗｉｄｔｈ",
    "Kinderermäßigung, Straße, Ærø, Łódź",
    "Svetog Save 12\r\n11000 Beograd\ttel: +381 11 123-456",
    "emoji 🎉🎈 radionice 👧🏽 za djecu",
    "ΟΔΟΣ οδός παιδιά",
    "--leading, trailing--",
    "Ⅻ ① ² test",
]


@pytest.mark.parametrize("dj_mode", ["dj", "d"])
@pytest.mark.parametrize("text", CORPUS)
def test_align_equals_normalise_for_match(text: str, dj_mode: str) -> None:
    aligned = align_text(text, dj_mode=dj_mode)
    assert aligned.text == match_key(text, dj_mode=dj_mode)
    assert len(aligned.starts) == len(aligned.ends) == len(aligned.text)


def test_match_key_is_normalise_for_match_outside_greek() -> None:
    for text in CORPUS:
        if "Σ" not in text and "ς" not in text:
            assert match_key(text) == normalise_for_match(text)


@pytest.mark.parametrize("text", CORPUS)
def test_offsets_are_monotonic_and_words_map_back(text: str) -> None:
    aligned = align_text(text)
    assert list(aligned.starts) == sorted(aligned.starts)
    assert all(s < e for s, e in zip(aligned.starts, aligned.ends, strict=True))
    pos = 0
    for word in aligned.text.split(" ") if aligned.text else []:
        start = aligned.text.index(word, pos)
        end = start + len(word)
        o_start, o_end = aligned.to_original(start, end)
        # one original char can yield several words ('½' -> '1 2'), so check containment
        assert word in match_key(text[o_start:o_end]).split(" ")
        pos = end


def test_digraph_and_cyrillic_offsets() -> None:
    text = "Rođendaonica i Ђурђевдан"
    aligned = align_text(text)
    assert aligned.text == "rodjendaonica i djurdjevdan"
    i = aligned.text.index("djurdjevdan")
    s, e = aligned.to_original(i, i + len("djurdjevdan"))
    assert text[s:e] == "Ђурђевдан"
    s, e = aligned.to_original(0, len("rodjendaonica"))
    assert text[s:e] == "Rođendaonica"
