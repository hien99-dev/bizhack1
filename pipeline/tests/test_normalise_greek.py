"""Greek: ELOT 743 transliteration, homoglyph repair, match keys, Greeklish and legacy charsets."""

from __future__ import annotations

import unicodedata

import pytest

from bizhack.lexicon.align import align_text, match_key
from bizhack.normalise import (
    decode_legacy_greek,
    detect_script,
    fold_ascii,
    greek_to_latin,
    greeklish_variants,
    has_greek,
    normalise_for_match,
    repair_homoglyphs,
    to_latin,
)


@pytest.mark.parametrize(
    ("greek", "latin"),
    [
        ("Γεώργιος Παπαδόπουλος", "Georgios Papadopoulos"),
        ("Χρήστος", "Christos"),
        ("Ιωάννης", "Ioannis"),  # not unidecode's 'Ioannes'
        ("Βασιλική", "Vasiliki"),  # not 'Basilike'
        ("Θεσσαλονίκη", "Thessaloniki"),
        ("ΘΕΣΣΑΛΟΝΙΚΗ", "THESSALONIKI"),
        ("Ψυχικό", "Psychiko"),
        ("Ελλάδα", "Ellada"),
        ("Ουρανία", "Ourania"),
        ("ΟΥΡΑΝΙΑ", "OURANIA"),
        ("εκδηλώσεις", "ekdiloseis"),
        # αυ/ευ/ηυ: v before vowels and voiced consonants, f before voiceless and at word end
        ("Ευάγγελος", "Evangelos"),
        ("Αύγουστος", "Avgoustos"),
        ("ΑΥΓΟΥΣΤΟΣ", "AVGOUSTOS"),
        ("Παύλος", "Pavlos"),
        ("Ευρώπη", "Evropi"),
        ("αυτό", "afto"),
        ("εκπαιδευτικά", "ekpaideftika"),
        ("Ζεύς", "Zefs"),
        ("ηύρα", "ivra"),
        # γγ ng, γκ gk everywhere (ELOT; the 'ng' reading is BGN/PCGN), γξ nx, γχ nch
        ("Άγγελος", "Angelos"),
        ("Ζαγκόρι", "Zagkori"),
        ("γκαράζ", "gkaraz"),
        ("Σφίγξ", "Sfinx"),
        ("Μελαγχολία", "Melancholia"),
        # μπ b word-initially, mp elsewhere; ντ nt
        ("Μπάμπης", "Bampis"),
        ("Ντίνος", "Ntinos"),
        # diaeresis / accent on the first vowel block the digraph (read before marks are dropped)
        ("αϋπνία", "aypnia"),
        ("Παΐσιος", "Paisios"),
        ("προϋπόθεση", "proypothesi"),
        ("άυλος", "aylos"),
        # polytonic and symbol variants
        ("Ἀθῆναι", "Athinai"),
        ("ΚΔΑΠ Δήμου Αθηναίων", "KDAP Dimou Athinaion"),
        ("Θ. Παπάς", "Th. Papas"),
        ("Hotel Ξενία 5*", "Hotel Xenia 5*"),
    ],
)
def test_elot_743(greek: str, latin: str) -> None:
    assert greek_to_latin(greek) == latin
    assert to_latin(greek, "el") == latin
    assert to_latin(greek, None) == latin


def test_not_unidecode_or_anyascii() -> None:
    assert greek_to_latin("Παπαδόπουλος") != "Papadopoylos"
    assert greek_to_latin("Χρήστος") != "Khrestos"


def test_decomposed_equals_composed() -> None:
    for word in ("Ευάγγελος", "αϋπνία", "Παΐσιος", "ΐ"):
        assert greek_to_latin(unicodedata.normalize("NFD", word)) == greek_to_latin(word)


def test_non_greek_text_untouched() -> None:
    assert greek_to_latin("Đorđe Ćirić 12") == "Đorđe Ćirić 12"
    assert to_latin("Ћирић", "el") == "Ćirić"  # Cyrillic still uses the auto rules


def test_detect_script_greek() -> None:
    assert detect_script("Εκδηλώσεις για παιδιά") == "Grek"
    assert detect_script("Hotel Ξενία") == "mixed"
    assert detect_script("ΚΔΑΠ", dominance=1.0) == "Grek"
    assert detect_script("Ћирић") == "Cyrl"
    assert detect_script("Ćirić") == "Latn"


def test_match_key_keeps_greek_script() -> None:
    # Lexicon terms for GR are Greek stems: accents and case dropped, final ς folded to σ.
    assert normalise_for_match("ΕΚΔΗΛΏΣΕΙΣ") == "εκδηλωσεισ"
    assert normalise_for_match("εκδηλώσεις") == "εκδηλωσεισ"
    assert normalise_for_match("Εκδηλώσεις για Παιδιά!") == "εκδηλωσεισ για παιδια"
    assert normalise_for_match("ΟΔΟΣ οδός") == "οδοσ οδοσ"
    assert normalise_for_match("Ἀθῆναι") == "αθηναι"
    assert normalise_for_match("Μαΐου ΜΑΪΟΥ") == "μαιου μαιου"
    assert normalise_for_match("τι;") == "τι"  # U+037E Greek question mark is punctuation


def test_match_key_elot_mode_is_ascii() -> None:
    assert normalise_for_match("Εκδηλώσεις για παιδιά", greek="elot") == "ekdiloseis gia paidia"
    assert fold_ascii("Παιδιά", greek="elot") == "Paidia"
    assert fold_ascii("Παιδιά") == "Παιδια"
    with pytest.raises(ValueError):
        fold_ascii("x", greek="iso")  # type: ignore[arg-type]


def test_homoglyph_repair_greek() -> None:
    latin_k = "KΔΑΠ"  # Latin K + Greek ΔΑΠ
    assert repair_homoglyphs(latin_k) == "ΚΔΑΠ"
    assert normalise_for_match(latin_k) == normalise_for_match("ΚΔΑΠ") == "κδαπ"
    assert greek_to_latin(latin_k) == "KDAP"
    assert repair_homoglyphs("ΚΔAΠ") == "ΚΔΑΠ"  # Latin A inside
    assert repair_homoglyphs("Ηotel") == "Hotel"  # Greek Η in a Latin word
    assert repair_homoglyphs("παιδiά") == "παιδιά"  # Latin i
    # pure tokens and all-ambiguous ties are left alone; length is preserved
    for text in ("ΚΑΙ", "KAI", "Hotel Ξενία", "ΑB", "Δelta"):
        assert len(repair_homoglyphs(text)) == len(text)
    assert repair_homoglyphs("Hotel Ξενία") == "Hotel Ξενία"
    assert repair_homoglyphs("ΑB") == "ΑB"


def test_homoglyph_repair_cyrillic_is_opt_in() -> None:
    word = "Cофия"  # Latin C
    assert repair_homoglyphs(word) == word
    assert repair_homoglyphs(word, cyrillic=True) == "София"
    assert repair_homoglyphs("Оsnovna", cyrillic=True) == "Osnovna"  # Cyrillic О in a Latin word
    assert normalise_for_match("Оsnovna škola") == "osnovna skola"  # existing behaviour unchanged


GREEK_CORPUS = [
    "ΕΚΔΗΛΏΣΕΙΣ για παιδιά: Σάββατο 13 Δεκεμβρίου",
    "Ἀθῆναι, Μαΐου, προϋπόθεση",
    unicodedata.normalize("NFD", "Παιδικές εκδηλώσεις στον Δήμο"),
    "ΚΔΑΠ «Ουράνιο Τόξο» — τηλ. 210 1234567",
]


@pytest.mark.parametrize("text", GREEK_CORPUS)
def test_lexicon_alignment_stays_consistent(text: str) -> None:
    # lexicon.align folds one grapheme cluster at a time; the Greek match key must agree.
    assert align_text(text).text == match_key(text) == normalise_for_match(text)


def test_mixed_tokens_align_after_repair() -> None:
    # The match key repairs homoglyphs; aligning the repaired text (same length) reproduces it.
    text = "Το KΔΑΠ μας"
    repaired = repair_homoglyphs(text)
    assert len(repaired) == len(text)
    assert align_text(repaired).text == normalise_for_match(text) == "το κδαπ μασ"


def test_greeklish_variants() -> None:
    variants = greeklish_variants("Χρήστος Παπαδόπουλος")
    assert variants[0] == "christos papadopoulos"  # ELOT first
    for v in ("xristos papadopoulos", "hristos papadopoulos", "christos papadopulos"):
        assert v in variants
    assert len(variants) == len(set(variants)) <= 32
    assert greeklish_variants("εκπαιδευτικά")[:3] == ["ekpaideftika", "ekpedeftika", "ekpaideutika"]
    theta = greeklish_variants("Θεσσαλονίκη")
    assert {"thessaloniki", "8essaloniki", "uessaloniki"} <= set(theta)
    omega = greeklish_variants("Ιωάννης")
    assert {"ioannis", "iwannis", "ioannhs"} <= set(omega)
    assert "ekdhlwseis" in greeklish_variants("εκδηλώσεις", limit=64)
    assert "paidakia" in greeklish_variants("παιδάκια")
    assert set(greeklish_variants("Ξενία")) >= {"xenia", "ksenia", "3enia"}
    assert "dinos" in greeklish_variants("Ντίνος")
    assert greeklish_variants("Βασίλης", limit=3) == ["vasilis", "basilis", "vasilhs"]


def test_greeklish_variants_non_greek_and_limit() -> None:
    assert greeklish_variants("Hotel Plaza") == ["hotel plaza"]
    assert greeklish_variants("") == []
    assert len(greeklish_variants("Θεόδωρος Χατζηγεωργίου Ψυχογιός", limit=5)) == 5


def test_has_greek() -> None:
    assert has_greek("Hotel Ξενία")
    assert not has_greek("Hotel Xenia")


def test_decode_legacy_greek_bytes() -> None:
    word = "Ελλάδα Άρτα, Ζαγόρι"
    assert decode_legacy_greek(word.encode("utf-8")) == word
    assert decode_legacy_greek(word.encode("cp1253")) == word
    assert decode_legacy_greek(word.encode("iso8859_7")) == word  # Ά is 0xB6 here, 0xA2 in cp1253


def test_decode_legacy_greek_mojibake_strings() -> None:
    word = "Εκδηλώσεις για παιδιά"
    assert decode_legacy_greek(word.encode("cp1253").decode("cp1252")) == word  # 'Åêäçëþóåéò ...'
    assert decode_legacy_greek(word.encode("utf-8").decode("cp1252")) == word  # 'Î•Îº...'
    assert decode_legacy_greek(word.encode("iso8859_7").decode("latin-1")) == word
    assert decode_legacy_greek("ÅëëÜäá") == "Ελλάδα"


@pytest.mark.parametrize("text", ["Café été à Paris", "Kinderermäßigung", "plain", "Ελλάδα", "Ćirić"])
def test_decode_legacy_greek_leaves_good_text(text: str) -> None:
    assert decode_legacy_greek(text) == text
