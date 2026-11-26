from __future__ import annotations

import random

import pytest

from bizhack.normalise.ids import (
    find_personal_ids,
    find_registry_ids,
    is_valid_jmbg,
    is_valid_oib,
    is_valid_rs_mb,
    is_valid_rs_pib,
)

RNG = random.Random(20261125)


# Independent reference implementations (written from the specs, not imported from the module).
def _iso7064_mod11_10(body: str) -> str:
    product = 10
    for ch in body:
        total = (int(ch) + product) % 10
        if total == 0:
            total = 10
        product = (2 * total) % 11
    check = 11 - product
    return "0" if check == 10 else str(check)


def make_oib(body10: str) -> str:
    return body10 + _iso7064_mod11_10(body10)


def make_pib(body8: str) -> str:
    return body8 + _iso7064_mod11_10(body8)


def make_jmbg(ddmmyyy: str, rr: str, bbb: str) -> str:
    d = [int(c) for c in ddmmyyy + rr + bbb]
    s = 7 * (d[0] + d[6]) + 6 * (d[1] + d[7]) + 5 * (d[2] + d[8])
    s += 4 * (d[3] + d[9]) + 3 * (d[4] + d[10]) + 2 * (d[5] + d[11])
    m = 11 - s % 11
    return ddmmyyy + rr + bbb + str(0 if m > 9 else m)


def _digits(n: int) -> str:
    return "".join(str(RNG.randrange(10)) for _ in range(n))


def _corrupt(value: str) -> str:
    last = (int(value[-1]) + 1 + RNG.randrange(9)) % 10
    return value[:-1] + str(last)


@pytest.mark.parametrize("body", [_digits(10) for _ in range(50)])
def test_oib_valid_and_corrupted(body: str) -> None:
    oib = make_oib(body)
    assert is_valid_oib(oib)
    assert not is_valid_oib(_corrupt(oib))


@pytest.mark.parametrize("value", ["", "1234567890", "123456789012", "1234567890a", "١٢٣٤٥٦٧٨٩٠١"])
def test_oib_rejects_malformed(value: str) -> None:
    assert not is_valid_oib(value)


@pytest.mark.parametrize("body", [_digits(8) for _ in range(30)])
def test_rs_pib(body: str) -> None:
    pib = make_pib(body)
    assert is_valid_rs_pib(pib)
    assert not is_valid_rs_pib(_corrupt(pib))


@pytest.mark.parametrize(
    ("mb", "pib"), [("17162543", "100002887"), ("20084693", "104052135"), ("20053658", "103920327")]
)
def test_published_serbian_company_ids(mb: str, pib: str) -> None:
    # Telekom Srbija, NIS, EPS: public registry identifiers of legal entities.
    assert is_valid_rs_mb(mb)
    assert is_valid_rs_pib(pib)
    assert not is_valid_rs_mb(_corrupt(mb))
    assert not is_valid_rs_mb(mb + "0")


def _jmbg_cases() -> list[str]:
    out = []
    for _ in range(40):
        day, month = RNG.randint(1, 28), RNG.randint(1, 12)
        year = RNG.choice([RNG.randint(1930, 1999), RNG.randint(2000, 2025)])
        out.append(
            make_jmbg(f"{day:02d}{month:02d}{year % 1000:03d}", f"{RNG.randint(0, 99):02d}", _digits(3))
        )
    return out


@pytest.mark.parametrize("jmbg", _jmbg_cases())
def test_jmbg_valid_and_corrupted(jmbg: str) -> None:
    assert is_valid_jmbg(jmbg)
    assert not is_valid_jmbg(_corrupt(jmbg))


def test_jmbg_rejects_impossible_dates_even_with_valid_checksum() -> None:
    assert not is_valid_jmbg(make_jmbg("3102990", "71", "000"))  # 31 Feb
    assert not is_valid_jmbg(make_jmbg("0013990", "71", "000"))  # month 13
    assert not is_valid_jmbg(make_jmbg("0001990", "71", "000"))  # day 0
    assert is_valid_jmbg(make_jmbg("2902000", "71", "000"))  # 29 Feb 2000 (leap year)
    assert not is_valid_jmbg("12345")


def test_find_personal_ids_reports_only_checksum_valid() -> None:
    oib = make_oib("1234567890")
    jmbg = make_jmbg("0101990", "71", "123")
    bad_oib = _corrupt(make_oib("9876543210"))
    text = f"OIB: {oib}, JMBG {jmbg}; broj {bad_oib}; IBAN HR1210010051863000160."
    hits = find_personal_ids(text)
    assert [(h.kind, h.value) for h in hits] == [("OIB", oib), ("JMBG", jmbg)]
    for h in hits:
        assert text[h.span[0] : h.span[1]] == h.value


def test_find_personal_ids_ignores_phone_numbers() -> None:
    # An 11-digit run that *is* OIB-valid and looks like +385 1 456789x.
    phone_digits = make_oib("3851456789")
    texts = [
        "+385 1 4567 890",
        "+382 20 123 456",
        "Tel. +385 1 4567 890, fax +385 1 4567 891",
        f"+{phone_digits}",
        f"+ {phone_digits}",
        f"tel: {phone_digits}",
        f"Mob: {phone_digits}",
        "0038514567890",
        "00382 20 123 456",
    ]
    for text in texts:
        assert find_personal_ids(text) == [], text
    assert [h.value for h in find_personal_ids(f"OIB {phone_digits}")] == [phone_digits]


def test_find_personal_ids_needs_exact_length_runs() -> None:
    oib = make_oib("1111111111")
    assert find_personal_ids(f"x{oib}9") == []
    assert find_personal_ids(f"9{oib}") == []
    assert [h.value for h in find_personal_ids(f"HR{oib}")] == [oib]  # VAT-style prefix


def test_find_registry_ids() -> None:
    oib = make_oib("5555555555")
    text = (
        "Telekom Srbija a.d., MB: 17162543, PIB: 100002887. "
        f"Muzej d.o.o., OIB {oib}. Матични број 20084693, ПИБ 104052135. MB: 17162544, PIB 12345678"
    )
    hits = [(h.kind, h.value) for h in find_registry_ids(text)]
    assert hits == [
        ("RS_MB", "17162543"),
        ("RS_PIB", "100002887"),
        ("HR_OIB", oib),
        ("RS_MB", "20084693"),
        ("RS_PIB", "104052135"),
    ]


def test_find_registry_ids_requires_label() -> None:
    assert find_registry_ids("Pozovite 17162543 ili 100002887") == []
