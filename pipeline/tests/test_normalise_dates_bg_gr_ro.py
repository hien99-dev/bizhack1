"""Bulgarian, Greek, Romanian and Hungarian dates; Orthodox/Western Easter anchors."""

from __future__ import annotations

from datetime import date

import pytest

from bizhack.normalise import moveable_feasts, orthodox_easter, parse_dates, western_easter

REF = date(2026, 11, 25)
DEC_13 = date(2026, 12, 13)


@pytest.mark.parametrize(
    "text",
    [
        # Bulgarian
        "13 декември 2026 г.",
        "13 ДЕКЕМВРИ 2026",
        "13.12.2026 г. от 18:00 ч.",
        "13.XII.2026 г.",
        "13 дек. 2026",
        "Неделя, 13 декември, 11 ч.",
        # Greek: genitive (the date form), nominative, caps without accents, colloquial, Greeklish
        "13 Δεκεμβρίου 2026",
        "Κυριακή 13 ΔΕΚΕΜΒΡΙΟΥ 2026",
        "13 δεκεμβριου",
        "13 Δεκέμβριος 2026",
        "13 Δεκέμβρη",
        "13 Δεκ. 2026",
        "13/12/2026",
        "13 Dekemvriou 2026",
        # Romanian
        "13 decembrie 2026",
        "duminică, 13 decembrie, ora 11:00",
        "13 dec. 2026",
        "13 DECEMBRIE 2026",
        # Hungarian
        "2026. december 13.",
        "2026. dec. 13.",
        "2026. 12. 13.",
    ],
)
def test_december_13(text: str) -> None:
    assert parse_dates(text, REF) == [DEC_13]


@pytest.mark.parametrize(
    ("names", "month"),
    [
        ("януари ян. Ιανουάριος Ιανουαρίου Ιανουάριο Γενάρης Γενάρη Ιαν. ianuarie ian. január", 1),
        ("февруари фев. февр. Φεβρουάριος Φεβρουαρίου Φλεβάρη Φεβ. februarie feb. febr. február", 2),
        ("март мар. Μάρτιος Μαρτίου Μάρτη martie mart. március márc.", 3),
        ("април апр. Απρίλιος Απριλίου Απρίλη aprilie apr. április", 4),
        ("май Μάιος Μαΐου ΜΑΪΟΥ Μάη Μαΐ. mai május", 5),
        ("юни Ιούνιος Ιουνίου Ιούνη Ιουν. iunie iun. június", 6),
        ("юли Ιούλιος Ιουλίου Ιούλη Ιουλ. iulie iul. július", 7),
        ("август авг. Αύγουστος Αυγούστου Αύγουστο Αυγ. august aug. augusztus", 8),
        ("септември сеп. септ. Σεπτέμβριος Σεπτεμβρίου Σεπτέμβρη septembrie sept. szeptember", 9),
        ("октомври окт. Οκτώβριος Οκτωβρίου Οκτώβρη Οκτ. octombrie oct. október", 10),
        ("ноември ное. ноем. Νοέμβριος Νοεμβρίου Νοέμβρη Νοε. noiembrie nov. noi. november", 11),
        ("декември дек. Δεκέμβριος Δεκεμβρίου Δεκέμβρη Δεκ. decembrie dec. december", 12),
    ],
)
def test_all_month_names(names: str, month: int) -> None:
    for name in names.split():
        assert parse_dates(f"5 {name} 2027", REF) == [date(2027, month, 5)], name


def test_day_lists_and_ordinals() -> None:
    assert parse_dates("20 και 21 Δεκεμβρίου", REF) == [date(2026, 12, 20), date(2026, 12, 21)]
    assert parse_dates("από 20 έως 23 Δεκεμβρίου 2026", REF) == [date(2026, 12, 20), date(2026, 12, 23)]
    assert parse_dates("την 1η Μαΐου 2027", REF) == [date(2027, 5, 1)]
    assert parse_dates("5 și 6 decembrie", REF) == [date(2026, 12, 5), date(2026, 12, 6)]
    assert parse_dates("5 и 6 декември", REF) == [date(2026, 12, 5), date(2026, 12, 6)]
    assert parse_dates("1-ви юни 2027", REF) == [date(2027, 6, 1)]
    assert parse_dates("2-ри март 2027", REF) == [date(2027, 3, 2)]
    assert parse_dates("Ziua Copilului, 1 Iunie", REF) == [date(2026, 6, 1)]  # nearest to REF


def test_cyrillic_roman_numerals() -> None:
    # 'ІХ' written with Cyrillic І and Х (which would otherwise fold to 'ih').
    assert parse_dates("Читалище „15.ІХ.1903“", REF) == [date(1903, 9, 15)]
    assert parse_dates("25.ХІ.2026 г.", REF) == [date(2026, 11, 25)]


def test_ambiguous_words_need_a_day_dot_or_year() -> None:
    assert parse_dates("am 2 noi copii", REF) == []  # 'noi' = we/new
    assert parse_dates("2 noi. 2026", REF) == [date(2026, 11, 2)]
    assert parse_dates("cu 2 mai mulți copii", REF) == []  # 'mai' = more
    assert parse_dates("2 mai multe ateliere", REF) == []
    assert parse_dates("1 mai 2027", REF) == [date(2027, 5, 1)]
    assert parse_dates("1 mai, ora 10", REF) == [date(2027, 5, 1)]
    assert parse_dates("5 ян", REF) == []
    assert parse_dates("май ли", REF) == []  # BG 'май' = maybe, no day number


def test_existing_formats_unchanged() -> None:
    assert parse_dates("15. lipnja 2026.", REF) == [date(2026, 6, 15)]
    assert parse_dates("June 15, 2026", REF) == [date(2026, 6, 15)]
    assert parse_dates("15.06.2026", REF) == [date(2026, 6, 15)]


@pytest.mark.parametrize(
    ("year", "orthodox", "western"),
    [
        (2024, date(2024, 5, 5), date(2024, 3, 31)),
        (2025, date(2025, 4, 20), date(2025, 4, 20)),
        (2026, date(2026, 4, 12), date(2026, 4, 5)),
        (2027, date(2027, 5, 2), date(2027, 3, 28)),
        (2028, date(2028, 4, 16), date(2028, 4, 16)),
        (2029, date(2029, 4, 8), date(2029, 4, 1)),
        (2030, date(2030, 4, 28), date(2030, 4, 21)),
        (2000, date(2000, 4, 30), date(2000, 4, 23)),
    ],
)
def test_easter(year: int, orthodox: date, western: date) -> None:
    assert orthodox_easter(year) == orthodox
    assert western_easter(year) == western
    assert orthodox_easter(year).weekday() == western_easter(year).weekday() == 6


def test_moveable_feasts() -> None:
    feasts = moveable_feasts(2027)
    assert feasts["easter"] == date(2027, 5, 2)
    assert feasts["clean_monday"] == date(2027, 3, 15)
    assert feasts["tsiknopempti"] == date(2027, 3, 4)
    assert feasts["lazarus_saturday"] == date(2027, 4, 24)
    assert feasts["palm_sunday"] == date(2027, 4, 25)
    assert feasts["pentecost"] == date(2027, 6, 20)
    assert moveable_feasts(2028)["clean_monday"] == date(2028, 2, 28)
    assert moveable_feasts(2026, orthodox=False)["easter"] == date(2026, 4, 5)
