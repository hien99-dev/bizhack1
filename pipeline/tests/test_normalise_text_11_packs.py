"""Cross-cutting text checks for the 11 country packs (RS HR BA ME MK SI AL XK BG GR RO)."""

from __future__ import annotations

import unicodedata

import pytest

from bizhack.lexicon.align import align_text, match_key
from bizhack.normalise import detect_script, fold_ascii, normalise_for_match, to_latin
from bizhack.normalise.text import LANGS

CORPUS = [
    "Радионице за децу — Ђорђе Ћирић",  # RS
    "Program za djecu, Rođendaonica",  # HR / BA / ME
    "Ѓорѓи Ќосе: работилници за деца",  # MK
    "Otroški vrtec Čebelica",  # SI
    "Fëmijët e Kosovës, çka?",  # AL / XK
    "Народно читалище „Съгласие 1869“: Коледна работилница",  # BG
    "ΕΚΔΗΛΏΣΕΙΣ για παιδιά — Ἀθῆναι, Μαΐου",  # GR
    "Şcoala Gimnazială „Mihai Eminescu” — serbare de Crăciun",  # RO (cedilla)
    unicodedata.normalize("NFD", "Școala Științe, Kovács Győr"),  # RO comma-below decomposed, HU
    "BRAS¸OV Mures¸",  # stray spacing cedilla
]


@pytest.mark.parametrize("text", CORPUS)
def test_align_matches_normalise_for_every_pack(text: str) -> None:
    for dj_mode in ("dj", "d"):
        assert align_text(text, dj_mode=dj_mode).text == match_key(text, dj_mode=dj_mode)
        assert match_key(text, dj_mode=dj_mode) == normalise_for_match(text, dj_mode=dj_mode)


@pytest.mark.parametrize("text", CORPUS)
def test_normalise_is_idempotent(text: str) -> None:
    once = normalise_for_match(text)
    assert normalise_for_match(once) == once
    ascii_once = normalise_for_match(text, greek="elot")
    assert ascii_once.isascii()
    assert normalise_for_match(ascii_once, greek="elot") == ascii_once


@pytest.mark.parametrize("lang", LANGS)
def test_to_latin_accepts_every_lang(lang: str) -> None:
    assert to_latin("plain", lang) == "plain"  # type: ignore[arg-type]
    assert to_latin("Παιδιά", lang) == "Paidia"  # type: ignore[arg-type]


def test_to_latin_rejects_unknown_lang() -> None:
    for lang in ("ru", "hu", "gr", ""):
        with pytest.raises(ValueError):
            to_latin("x", lang)  # type: ignore[arg-type]


def test_lang_specific_romanisation() -> None:
    assert to_latin("Цветан", "bg") == "Tsvetan"
    assert to_latin("Цветан", "sr") == "Cvetan"
    assert to_latin("Цветан", "mk") == "Cvetan"
    assert to_latin("Ştefan", "ro") == "Ștefan"
    assert to_latin("Ştefan", None) == "Ştefan"  # display form only with lang='ro'


def test_fold_ascii_letters_are_ascii_for_supported_scripts() -> None:
    for text in CORPUS:  # punctuation such as '—' is preserved by design
        assert all(c.isascii() for c in fold_ascii(text, greek="elot") if c.isalpha()), text


def test_detect_script_dominance() -> None:
    assert detect_script("Σχολείο school", dominance=1.0) == "mixed"
    assert detect_script("Σχολείο" * 20 + " www.sch.gr") == "Grek"
    assert detect_script("Читалище „Съгласие“") == "Cyrl"
    assert detect_script("Școala") == "Latn"
