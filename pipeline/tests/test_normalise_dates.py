from __future__ import annotations

from datetime import date

import pytest

from bizhack.normalise.dates import parse_dates

REF = date(2026, 11, 25)
JUNE_15 = date(2026, 6, 15)


@pytest.mark.parametrize(
    "text",
    [
        "15. lipnja 2026.",
        "15. lipanj 2026",
        "15.06.2026",
        "15.6.2026.",
        "15. 6. 2026.",
        "15/06/2026",
        "2026-06-15",
        "2026-06-15T18:00:00+02:00",
        "15. VI. 2026.",
        "15. jun 2026",
        "15. juna 2026.",
        "15. јун 2026.",
        "15. јуна 2026. године",
        "15 јуни 2026",
        "15. junij 2026",
        "15. junija 2026",
        "15 qershor 2026",
        "15 Qershorit 2026",
        "June 15, 2026",
        "June 15th 2026",
        "15th June 2026",
        "15 June, 2026",
        "Subota, 15. LIPNJA 2026. u 18 sati",
    ],
)
def test_formats(text: str) -> None:
    assert parse_dates(text, REF) == [JUNE_15]


def test_missing_year_resolves_to_nearest() -> None:
    assert parse_dates("1. oktobra", REF) == [date(2026, 10, 1)]
    assert parse_dates("15. januara", REF) == [date(2027, 1, 15)]
    assert parse_dates("June 15", date(2026, 1, 10)) == [date(2026, 6, 15)]
    assert parse_dates("20. prosinca", date(2027, 2, 1)) == [date(2026, 12, 20)]


@pytest.mark.parametrize(
    ("names", "month"),
    [
        ("siječanj siječnja januar januara јануар јануара januarja јануари janar january", 1),
        ("veljača veljače februar februara фебруар februarja февруари shkurt february", 2),
        ("ožujak ožujka mart marta март marec marca mars march", 3),
        ("travanj travnja april aprila април prill", 4),
        ("svibanj svibnja maj maja мај maja may", 5),
        ("lipanj lipnja jun juna juni јун јуна junij junija јуни qershor june", 6),
        ("srpanj srpnja jul jula juli јул јула julij julija јули korrik july", 7),
        ("kolovoz kolovoza avgust avgusta august augusta август avgusta gusht", 8),
        ("rujan rujna septembar septembra септембар september септември shtator", 9),
        ("listopad listopada oktobar oktobra октобар oktober октомври tetor october", 10),
        ("studeni studenoga studenog novembar novembra новембар november ноември nëntor", 11),
        ("prosinac prosinca decembar decembra децембар december декември dhjetor", 12),
    ],
)
def test_month_tables(names: str, month: int) -> None:
    for name in names.split():
        assert parse_dates(f"3. {name} 2026.", REF) == [date(2026, month, 3)], name


def test_day_lists_and_ranges() -> None:
    assert parse_dates("15. i 16. lipnja 2026.", REF) == [date(2026, 6, 15), date(2026, 6, 16)]
    assert parse_dates("15.-17. oktobra 2026", REF) == [date(2026, 10, 15), date(2026, 10, 17)]
    assert parse_dates("od 3. do 5. jula", REF) == [date(2026, 7, 3), date(2026, 7, 5)]


def test_multiple_dates_unique_in_order() -> None:
    text = "Radionice 1. 12. 2026., zatim 15. prosinca 2026. i ponovno 1.12.2026."
    assert parse_dates(text, REF) == [date(2026, 12, 1), date(2026, 12, 15)]


@pytest.mark.parametrize(
    "text",
    [
        "31.02.2026",
        "32. lipnja 2026",
        "15.13.2026",
        "u 18.30 sati",
        "verzija 1.2.3",
        "cijena 15,00 kn",
        "1 nov stan",  # bare abbreviation without dot or year
        "lipanj 2026",  # no day
        "June 2026",
        "",
    ],
)
def test_no_false_dates(text: str) -> None:
    assert parse_dates(text, REF) == []


def test_abbreviations_with_dot_or_year() -> None:
    assert parse_dates("Nov. 1", REF) == [date(2026, 11, 1)]
    assert parse_dates("Nov 1, 2026", REF) == [date(2026, 11, 1)]
    assert parse_dates("1. okt. 2026.", REF) == [date(2026, 10, 1)]
