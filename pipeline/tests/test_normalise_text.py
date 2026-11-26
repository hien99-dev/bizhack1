from __future__ import annotations

import pytest

from bizhack.normalise.text import detect_script, fold_ascii, normalise_for_match, to_latin


@pytest.mark.parametrize(
    ("text", "dj", "d"),
    [
        ("Đorđević", "djordjevic", "dordevic"),
        ("Ђорђевић", "djordjevic", "dordevic"),
        ("ĐORĐEVIĆ", "djordjevic", "dordevic"),
        ("Ćirić", "ciric", "ciric"),
    ],
)
def test_dj_modes(text: str, dj: str, d: str) -> None:
    assert normalise_for_match(text) == dj
    assert normalise_for_match(text, dj_mode="d") == d


def test_fold_ascii_dj_modes_preserve_case() -> None:
    assert fold_ascii("Đorđević") == "Djordjevic"
    assert fold_ascii("Đorđević", dj_mode="d") == "Dordevic"
    assert fold_ascii("ĐORĐEVIĆ") == "DJORDJEVIC"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ћирић", "ciric"),
        ("Ѓорѓиевски", "gjorgjievski"),
        ("Дечја недеља", "decja nedelja"),
        ("Dječji tjedan", "djecji tjedan"),
        ("дјеца и родитељи", "djeca i roditelji"),
        ("Ќосе", "kjose"),
        ("Ѕвезда", "dzvezda"),
        ("Џеп Цеца Хрватска Жабаљ Чачак Шабац", "dzep ceca hrvatska zabalj cacak sabac"),
        ("Љиљана Њива", "ljiljana njiva"),
        ("С́екира и З́ет", "sekira i zet"),
        ("Śekira źet", "sekira zet"),
        ("fëmijë çka", "femije cka"),
        ("otroški vrtec", "otroski vrtec"),
    ],
)
def test_normalise_for_match(text: str, expected: str) -> None:
    assert normalise_for_match(text) == expected


def test_not_unidecode() -> None:
    # Unidecode would give 'tshiritsh' / 'Ts...' / 'Kh...' / 'Dzh...' and đ -> d.
    assert normalise_for_match("Ћирић") != "tshiritsh"
    assert normalise_for_match("Цвијета Хаџић") == "cvijeta hadzic"
    assert normalise_for_match("đak") == "djak"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ОШ Vuk Karadžić", "os vuk karadzic"),
        ("Оsnovna škola", "osnovna skola"),  # Cyrillic О homoglyph
        ("Дечја nedelja 2026", "decja nedelja 2026"),
        ("Радионице za decu i родитеље", "radionice za decu i roditelje"),
    ],
)
def test_mixed_script(text: str, expected: str) -> None:
    assert normalise_for_match(text) == expected


def test_cyrillic_latin_twins_match() -> None:
    cyr = "Радионице за децу у Дечјем културном центру, 15. јун"
    lat = "Radionice za decu u Dečjem kulturnom centru, 15. jun"
    assert normalise_for_match(cyr) == normalise_for_match(lat)


def test_punctuation_and_whitespace() -> None:
    assert normalise_for_match("  OŠ „Vuk Karadžić“,\tBeograd!! ") == "os vuk karadzic beograd"
    assert normalise_for_match("Karadžić-Vuković") == "karadzicvukovic"  # intra-word hyphen dropped
    assert normalise_for_match("O'Brien O’Neill") == "obrien oneill"
    assert normalise_for_match("rock - n - roll") == "rock n roll"  # spaced hyphen is punctuation
    assert normalise_for_match("5–12 godina") == "5 12 godina"  # en dash is not a hyphen
    assert normalise_for_match("d.o.o.") == "d o o"
    assert normalise_for_match("Dje­ca​ igra") == "djeca igra"  # soft hyphen, ZWSP
    assert normalise_for_match("") == ""
    assert normalise_for_match("!!!") == ""


def test_fold_ascii_keeps_punctuation_and_case() -> None:
    assert fold_ascii("OŠ „Vuk Karadžić“ – Beograd") == 'OS "Vuk Karadzic" – Beograd'
    assert fold_ascii("ЉУБОВ Љубов") == "LJUBOV Ljubov"
    assert fold_ascii("ЃОРЃИЕВСКИ") == "GJORGJIEVSKI"
    assert fold_ascii("plain ascii, kept.") == "plain ascii, kept."


def test_normalise_is_idempotent() -> None:
    for s in ["Ђорђе Đurić", "ОШ „Вук“", "Śekira-Źet", "Ѓорѓи Ќосе", "fëmijë"]:
        once = normalise_for_match(s)
        assert normalise_for_match(once) == once


def test_decomposed_input_equals_composed() -> None:
    assert normalise_for_match("Karadžić") == normalise_for_match("Karadžić")
    assert normalise_for_match("Ѓорѓи") == "gjorgji"  # decomposed Ѓ


def test_invalid_dj_mode() -> None:
    with pytest.raises(ValueError):
        normalise_for_match("x", dj_mode="dz")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        fold_ascii("x", dj_mode="")  # type: ignore[arg-type]


def test_to_latin() -> None:
    assert to_latin("Ћирић") == "Ćirić"
    assert to_latin("Ђорђевић", "sr") == "Đorđević"
    assert to_latin("Ѓорѓиевски", "mk") == "Gjorgjievski"
    assert to_latin("Ќосе Ѕвезда", "mk") == "Kjose Dzvezda"
    assert to_latin("ЃОРЃИ", "mk") == "GJORGJI"
    assert to_latin("С́екира З́ет", "me") == "Śekira Źet"
    assert to_latin("ЉУБОВ", "sr") == "LJUBOV"
    assert to_latin("Ѓорѓи Ђорђе", None) == "Gjorgji Đorđe"
    assert to_latin("already Latin č") == "already Latin č"
    assert to_latin("Ѓорѓи", "sr") == "Gjorgji"  # letters outside the sr table use the union
    with pytest.raises(ValueError):
        to_latin("x", "ru")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ћирић", "Cyrl"),
        ("Ćirić", "Latn"),
        ("ОШ Vuk", "mixed"),
        ("12345 !?", "none"),
        ("", "none"),
        ("Основна школа „Вук Караџић“ www.osvuk.edu.rs" + " школа" * 20, "Cyrl"),
    ],
)
def test_detect_script(text: str, expected: str) -> None:
    assert detect_script(text) == expected


def test_detect_script_strict() -> None:
    assert detect_script("Школа school", dominance=1.0) == "mixed"
    assert detect_script("Школа", dominance=1.0) == "Cyrl"
