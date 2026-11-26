"""BG ЕИК/ЕГН, GR ΑΦΜ and RO CUI/CNP: validators and finders, on algorithmically generated IDs."""

from __future__ import annotations

import random
from datetime import date, timedelta

import pytest

from bizhack.normalise import (
    find_personal_ids,
    find_registry_ids,
    is_valid_bg_egn,
    is_valid_bg_eik,
    is_valid_gr_afm,
    is_valid_jmbg,
    is_valid_ro_cnp,
    is_valid_ro_cui,
)
from bizhack.normalise.ids import bg_egn_birth_date, ro_cnp_birth_date

RNG = random.Random(20261125)


# Independent reference implementations (written from the specs, not imported from the module).
def _mod11(digits: str, weights: tuple[int, ...] | range) -> int:
    return sum(int(d) * w for d, w in zip(digits, weights, strict=True)) % 11


def make_eik9(body8: str) -> str:
    r = _mod11(body8, range(1, 9))
    if r == 10:
        r = _mod11(body8, range(3, 11))
    return body8 + str(0 if r == 10 else r)


def make_eik13(eik9: str, extra3: str) -> str:
    body = (eik9 + extra3)[8:12]
    r = _mod11(body, (2, 7, 3, 5))
    if r == 10:
        r = _mod11(body, (4, 9, 5, 7))
    return eik9 + extra3 + str(0 if r == 10 else r)


def make_egn(born: date, region3: str) -> str:
    mm = born.month + (40 if born.year >= 2000 else 20 if born.year < 1900 else 0)
    body = f"{born.year % 100:02d}{mm:02d}{born.day:02d}{region3}"
    r = _mod11(body, (2, 4, 8, 5, 10, 9, 7, 3, 6))
    return body + str(0 if r == 10 else r)


def make_afm(body8: str) -> str:
    return body8 + str(sum(int(d) * 2 ** (8 - i) for i, d in enumerate(body8)) % 11 % 10)


def make_cui(body: str) -> str:
    key = "753217532"[-len(body) :]
    r = sum(int(d) * int(k) for d, k in zip(body, key, strict=True)) * 10 % 11
    return body + str(0 if r == 10 else r)


def make_cnp(sex: int, born: date, county: int, serial: str) -> str:
    body = f"{sex}{born.year % 100:02d}{born.month:02d}{born.day:02d}{county:02d}{serial}"
    r = _mod11(body, (2, 7, 9, 1, 4, 6, 3, 5, 8, 2, 7, 9))
    return body + str(1 if r == 10 else r)


def make_jmbg(body12: str) -> str:
    m = 11 - _mod11(body12, (7, 6, 5, 4, 3, 2, 7, 6, 5, 4, 3, 2))
    return body12 + str(0 if m > 9 else m)


def _digits(n: int) -> str:
    return "".join(str(RNG.randrange(10)) for _ in range(n))


def _corrupt(value: str) -> str:
    last = (int(value[-1]) + 1 + RNG.randrange(9)) % 10
    return value[:-1] + str(last)


def _date(lo: int, hi: int) -> date:
    start = date(lo, 1, 1)
    return start + timedelta(days=RNG.randrange((date(hi, 12, 31) - start).days))


# --- Bulgaria ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("body", [_digits(8) for _ in range(60)])
def test_bg_eik9(body: str) -> None:
    eik = make_eik9(body)
    assert is_valid_bg_eik(eik)
    assert not is_valid_bg_eik(_corrupt(eik))


@pytest.mark.parametrize("body", [_digits(8) for _ in range(30)])
def test_bg_eik13(body: str) -> None:
    eik13 = make_eik13(make_eik9(body), _digits(3))
    assert is_valid_bg_eik(eik13)
    assert not is_valid_bg_eik(_corrupt(eik13))
    bad_prefix = _corrupt(make_eik9(body)) + eik13[9:]
    assert not is_valid_bg_eik(bad_prefix)  # the 9-digit head must be valid too


def test_published_bg_eiks() -> None:
    # Chitalishta EIKs from the Registry Agency / chitalishta map (legal entities, public).
    for eik in ("000253021", "000184123", "101116350", "175643404"):  # 175643404 uses the 3..10 rule
        assert is_valid_bg_eik(eik)
    for bad in ("", "12345678", "1234567890", "00025302a", "0002530211", "000000000"):
        assert not is_valid_bg_eik(bad)


def _egn_cases() -> list[tuple[date, str]]:
    return [(_date(1900, 2025), _digits(3)) for _ in range(60)] + [(_date(1850, 1899), _digits(3))]


@pytest.mark.parametrize(("born", "region"), _egn_cases())
def test_bg_egn(born: date, region: str) -> None:
    egn = make_egn(born, region)
    assert is_valid_bg_egn(egn)
    assert bg_egn_birth_date(egn) == born
    assert not is_valid_bg_egn(_corrupt(egn))


def test_bg_egn_month_encoding_and_bad_dates() -> None:
    assert bg_egn_birth_date(make_egn(date(2005, 3, 9), "123")) == date(2005, 3, 9)  # month 43
    assert make_egn(date(2005, 3, 9), "123")[2:4] == "43"
    assert make_egn(date(1885, 7, 1), "000")[2:4] == "27"
    body = "750231123"  # 31 Feb
    r = _mod11(body, (2, 4, 8, 5, 10, 9, 7, 3, 6))
    assert not is_valid_bg_egn(body + str(0 if r == 10 else r))
    assert not is_valid_bg_egn("0887651034")  # BG mobile number: month 87 does not exist


# --- Greece -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("body", [_digits(8) for _ in range(60)])
def test_gr_afm(body: str) -> None:
    afm = make_afm(body)
    if afm == "000000000":
        return
    assert is_valid_gr_afm(afm)
    assert is_valid_gr_afm("EL" + afm)
    assert is_valid_gr_afm("EL " + afm)
    assert not is_valid_gr_afm(_corrupt(afm))


def test_gr_afm_rejects_malformed() -> None:
    for bad in ("000000000", "", "12345678", "1234567890", "EL12345678x"):
        assert not is_valid_gr_afm(bad)


# --- Romania ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("body", [str(RNG.randint(1, 9)) + _digits(RNG.randint(0, 8)) for _ in range(60)])
def test_ro_cui(body: str) -> None:
    cui = make_cui(body)
    assert is_valid_ro_cui(cui)
    assert is_valid_ro_cui("RO" + cui)
    assert is_valid_ro_cui(f"RO {cui}")
    assert not is_valid_ro_cui(_corrupt(cui))


def test_ro_cui_published_and_malformed() -> None:
    assert is_valid_ro_cui("4905584")  # a school CUI tested live against ANAF in the research
    for bad in ("", "1", "12345678901", "0123456", "RO", "49055a4"):
        assert not is_valid_ro_cui(bad)


_COUNTIES = [*range(1, 49), 51, 52, 70]


def _cnp_cases() -> list[str]:
    out = []
    for _ in range(60):
        sex = RNG.choice([1, 2, 5, 6])
        born = _date(1930, 1999) if sex in (1, 2) else _date(2000, 2024)
        out.append(make_cnp(sex, born, RNG.choice(_COUNTIES), _digits(3)))
    out.append(make_cnp(3, _date(1850, 1899), 12, "001"))
    out.append(make_cnp(7, date(1985, 4, 2), 40, "123"))  # resident foreigner
    return out


@pytest.mark.parametrize("cnp", _cnp_cases())
def test_ro_cnp(cnp: str) -> None:
    assert is_valid_ro_cnp(cnp)
    assert not is_valid_ro_cnp(_corrupt(cnp))


def test_ro_cnp_rules() -> None:
    assert ro_cnp_birth_date(make_cnp(5, date(2010, 2, 28), 40, "001")) == date(2010, 2, 28)
    assert ro_cnp_birth_date(make_cnp(2, date(1971, 7, 3), 44, "155")) == date(1971, 7, 3)
    assert not is_valid_ro_cnp(make_cnp(1, date(1990, 1, 1), 60, "001"))  # county 60 does not exist
    assert not is_valid_ro_cnp("0" + make_cnp(1, date(1990, 1, 1), 1, "001")[1:])  # sex digit 0
    body = "199023112345"  # 31 Feb
    assert not is_valid_ro_cnp(body + "1")


# --- finders ----------------------------------------------------------------------------------------


def test_find_personal_ids_new_schemes() -> None:
    egn = make_egn(date(1975, 2, 3), "456")
    cnp = make_cnp(2, date(1980, 5, 17), 12, "345")
    text = f"ЕГН {egn}; CNP: {cnp}; IBAN RO49AAAA1B31007593840000."
    hits = find_personal_ids(text)
    assert [(h.kind, h.value) for h in hits] == [("EGN", egn), ("CNP", cnp)]
    for h in hits:
        assert text[h.span[0] : h.span[1]] == h.value


def test_find_personal_ids_country_filter() -> None:
    egn = make_egn(date(1975, 2, 3), "456")
    cnp = make_cnp(1, date(1981, 6, 1), 40, "111")
    text = f"{egn} {cnp}"
    assert [h.kind for h in find_personal_ids(text, country="BG")] == ["EGN"]
    assert [h.kind for h in find_personal_ids(text, country="ro")] == ["CNP"]
    assert find_personal_ids(text, country="GR") == []
    assert [h.kind for h in find_personal_ids(text, country="RS")] == []  # neither is a JMBG
    assert [h.kind for h in find_personal_ids(text)] == ["EGN", "CNP"]
    jmbg = make_jmbg("010199071000")  # OIB/JMBG stay detected whatever the country
    assert is_valid_jmbg(jmbg)
    assert [h.kind for h in find_personal_ids(jmbg, country="BG")] == ["JMBG"]
    assert [h.kind for h in find_personal_ids(jmbg, country="GR")] == ["JMBG"]


def test_find_personal_ids_skips_1800s_and_phones() -> None:
    old = make_egn(date(1888, 5, 5), "000")
    assert is_valid_bg_egn(old)
    assert find_personal_ids(f"x {old} x") == []  # valid encoding, but nobody alive was born then
    egn = make_egn(date(1975, 2, 3), "456")
    cnp = make_cnp(2, date(1980, 5, 17), 12, "345")
    for text in (f"тел: {egn}", f"Τηλ. {egn}", f"mobil: {cnp}", f"+{egn}", f"+ {cnp}", f"Κιν.: {egn}"):
        assert find_personal_ids(text) == [], text


def test_find_personal_ids_jmbg_cnp_collision() -> None:
    both = None
    for _ in range(20000):
        cand = make_cnp(RNG.choice([1, 2]), _date(1930, 1999), RNG.choice(_COUNTIES), _digits(3))
        if is_valid_jmbg(cand):
            both = cand
            break
    assert both is not None
    assert [h.kind for h in find_personal_ids(both)] == ["JMBG"]  # backward compatible default
    assert [h.kind for h in find_personal_ids(both, country="RO")] == ["CNP"]


def test_find_registry_ids_bg_gr_ro() -> None:
    eik = make_eik9("17564340")
    eik13 = make_eik13(make_eik9("12345678"), "001")
    afm = make_afm("09401420")
    cui = make_cui("490558")
    text = (
        f"Читалище „Братство“, ЕИК/БУЛСТАТ: 000253021. Клон ЕИК {eik13}. EIK {eik}. "
        f"ΑΦΜ: {afm} ΔΟΥ ΦΑΕ Αθηνών, Α.Φ.Μ. EL{afm}. "
        f"CUI: RO{cui}, C.I.F. {cui}, Cod fiscal {cui}, Cod de identificare fiscală: {cui}."
    )
    hits = [(h.kind, h.value) for h in find_registry_ids(text)]
    assert hits == [
        ("BG_EIK", "000253021"),
        ("BG_EIK", eik13),
        ("BG_EIK", eik),
        ("GR_AFM", afm),
        ("GR_AFM", afm),
        ("RO_CUI", cui),
        ("RO_CUI", cui),
        ("RO_CUI", cui),
        ("RO_CUI", cui),
    ]
    for h in find_registry_ids(text):
        assert text[h.span[0] : h.span[1]] == h.value


def test_find_registry_ids_mixed_with_existing_schemes_in_order() -> None:
    afm = make_afm("12345678")
    text = f"PIB: 100002887, ΑΦΜ {afm}, MB: 17162543"
    assert [h.kind for h in find_registry_ids(text)] == ["RS_PIB", "GR_AFM", "RS_MB"]


def test_find_registry_ids_rejects_bad_and_unlabelled() -> None:
    afm = make_afm("12345678")
    assert find_registry_ids(f"Τηλ. {afm}") == []
    assert find_registry_ids(f"ΑΦΜ {_corrupt(afm)}") == []
    assert find_registry_ids(f"ЕИК {_corrupt(make_eik9('11111111'))}") == []
    assert find_registry_ids(f"CUI {_corrupt(make_cui('490558'))}") == []
    assert find_registry_ids("Circuit 4905584") == []
