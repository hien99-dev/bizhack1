"""Romanian (and Hungarian-minority) diacritics: folds, mojibake repair, display form."""

from __future__ import annotations

import unicodedata

import pytest

from bizhack.lexicon.align import align_text, match_key
from bizhack.normalise import (
    display_ro,
    fix_ro_mojibake,
    fold_ascii,
    normalise_for_match,
    ro_ortho_key,
    to_latin,
)

COMMA = "Școala Științe Țară București"
CEDILLA = "Şcoala Ştiinţe Ţară Bucureşti"
DECOMPOSED_COMMA = unicodedata.normalize("NFD", COMMA)  # s/t + U+0326
DECOMPOSED_CEDILLA = "Şcoala Ştiinţe Ţară Bucureşti"
STRAY = "S¸coala S¸tiint¸e T¸ară Bucures¸ti"  # spacing cedilla U+00B8 after the letter


@pytest.mark.parametrize("text", [COMMA, CEDILLA, DECOMPOSED_COMMA, DECOMPOSED_CEDILLA, STRAY])
def test_all_four_encodings_fold_alike(text: str) -> None:
    assert normalise_for_match(text) == "scoala stiinte tara bucuresti"
    assert display_ro(text) == COMMA


def test_fold_romanian_and_hungarian_letters() -> None:
    assert normalise_for_match("Mănăstirea Bârsana, Târgu Mureș, Întâlnire") == (
        "manastirea barsana targu mures intalnire"
    )
    assert normalise_for_match("Kovács István, Győr, Szőke Ünnepség, Ágnes Éva Íz Óvoda Úr Ű") == (
        "kovacs istvan gyor szoke unnepseg agnes eva iz ovoda ur u"
    )
    assert fold_ascii("ŞCOALA Ţară") == "SCOALA Tara"
    assert normalise_for_match("BRAS¸OV") == "brasov"
    assert normalise_for_match("a ¸ b") == "a b"  # stray cedilla on its own is dropped


RO_CORPUS = [CEDILLA, COMMA, STRAY, DECOMPOSED_CEDILLA, "Serbarea de Crăciun la Palatul Copiilor, Kovács"]


@pytest.mark.parametrize("text", RO_CORPUS)
def test_lexicon_alignment_stays_consistent(text: str) -> None:
    assert align_text(text).text == match_key(text) == normalise_for_match(text)


def test_display_ro() -> None:
    assert display_ro("Ştefan Ţurcanu") == "Ștefan Țurcanu"
    assert display_ro("Crǎciunul") == "Crăciunul"  # a-caron seen live for ă
    assert display_ro("Kovács István") == "Kovács István"
    assert to_latin("Ştefan", "ro") == "Ștefan"


@pytest.mark.parametrize(
    ("broken", "fixed"),
    [
        # UTF-8 read as Windows-1252
        ("È™coala", "școala"),
        ("BucureÈ™ti", "București"),
        ("È›arÄƒ", "țară"),
        ("È˜COALA", "ȘCOALA"),
        ("ÈšARA", "ȚARA"),
        ("BucureÅŸti", "Bucureşti"),  # cedilla stays cedilla (display_ro converts)
        ("Å£arÄƒ", "ţară"),
        ("ÅžCOALA", "ŞCOALA"),
        ("Ã®n cÃ¢mp", "în câmp"),
        ("ÃŽN", "ÎN"),
        ("Ä‚", "Ă"),
        ("Kovأ", "Kovأ"),  # untouched: not a mojibake sequence
        ("Ã¡gnes Ã©va GyÅ‘r", "ágnes éva Győr"),
        ("â€žTeatru de animaÈ›ieâ€\x9d", "„Teatru de animație”"),
        # UTF-8 read as Windows-1250
        ("BucureÄŤti", "BucureÄŤti"),  # not a valid sequence: left alone
        ("BucureČ™ti", "București"),
        ("ČšARA", "ȚARA"),
        ("activitÄ\x83Č›i", "activități"),
        ("BucureĹźti", "Bucureşti"),
        ("ĹŁara", "ţara"),
        ("Ă®n cĂ˘mp", "în câmp"),
    ],
)
def test_fix_ro_mojibake_utf8_families(broken: str, fixed: str) -> None:
    assert fix_ro_mojibake(broken) == fixed


def test_fix_ro_mojibake_cp1250_read_as_cp1252() -> None:
    raw = "ªcoala Gimnazialã din Bucureºti, þara noastrã, ÞARA"
    assert fix_ro_mojibake(raw) == "Școala Gimnazială din București, țara noastră, ȚARA"
    assert fix_ro_mojibake("Ã®n") == "în"  # the UTF-8 family wins over the single-byte 'Ã' -> 'Ă'
    # the single-byte map is ambiguous, so it needs º/ª/þ/Þ next to a letter (or legacy_1250=True)
    assert fix_ro_mojibake("São Paulo, nº 5") == "São Paulo, nº 5"
    assert fix_ro_mojibake("casã") == "casã"
    assert fix_ro_mojibake("casã", legacy_1250=True) == "casă"
    assert fix_ro_mojibake("Bucureºti", legacy_1250=False) == "Bucureºti"


@pytest.mark.parametrize(
    "text",
    [COMMA, CEDILLA, "ÎŞI PĂŞUNE ĂŞ", "Kovács István Győr", "Café São", "Tel. 0722 123 456", "plain"],
)
def test_fix_ro_mojibake_leaves_correct_text(text: str) -> None:
    assert fix_ro_mojibake(text) == unicodedata.normalize("NFC", text)


def _misread(text: str, encoding: str) -> str:
    """UTF-8 bytes decoded with a Windows code page the way browsers do (undefined bytes -> C1)."""
    out = []
    for b in text.encode("utf-8"):
        try:
            out.append(bytes([b]).decode(encoding))
        except UnicodeDecodeError:
            out.append(chr(b))
    return "".join(out)


ROUND_TRIP = [
    "Școala Gimnazială „Mihai Eminescu” – activități extrașcolare",
    "Bucureşti, Ţara Bârsei, Întâlnire în Sălaj",
    "ȘCOALA ȚĂRII, ÎNSCRIERI",
    "Kovács István, Győr, Szőke Ünnepség",
]


@pytest.mark.parametrize("text", ROUND_TRIP)
@pytest.mark.parametrize("encoding", ["cp1252", "cp1250"])
def test_fix_ro_mojibake_round_trip(text: str, encoding: str) -> None:
    broken = _misread(text, encoding)
    assert broken != text
    assert fix_ro_mojibake(broken) == text


def test_fix_ro_mojibake_xlsx_artefacts_and_display() -> None:
    assert fix_ro_mojibake("_x000D_\nAsociaţia Copiii") == "\nAsociaţia Copiii"
    assert display_ro(fix_ro_mojibake("BucureÅŸti")) == "București"
    assert fix_ro_mojibake("oraº") == "oraș"
    assert fix_ro_mojibake("ºi") == "și"


def test_ro_ortho_key() -> None:
    assert ro_ortho_key("român") == ro_ortho_key("romîn") == "romin"
    assert ro_ortho_key("câmp") == ro_ortho_key("cîmp") == "cimp"
    assert ro_ortho_key("Ştefan") == "stefan"
