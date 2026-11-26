"""Checksum validators and finders for Balkan personal and registry identifiers.

Detection is checksum-based, never digit-count based: 10/11/13-digit runs are common in phone
numbers (+385..., 00382..., Greek 2101234567), so only runs that pass the OIB / JMBG / EGN / CNP
check (including a plausible birth date) are reported.

Personal: HR OIB (11), JMBG/EMŠO (13), BG EGN (10), RO CNP (13).
Registry: HR_OIB, RS_PIB, RS_MB, BG_EIK (ЕИК/БУЛСТАТ, 9 or 13), GR_AFM (ΑΦΜ, 9), RO_CUI (CUI/CIF, 2-10).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal, NamedTuple

IdKind = Literal["OIB", "JMBG", "EGN", "CNP"]
RegistryScheme = Literal["HR_OIB", "RS_PIB", "RS_MB", "BG_EIK", "GR_AFM", "RO_CUI"]


class IdMatch(NamedTuple):
    kind: str
    value: str
    span: tuple[int, int]


def _digits(value: str, n: int) -> list[int] | None:
    s = value.strip()
    return [int(c) for c in s] if len(s) == n and s.isascii() and s.isdigit() else None


def iso7064_mod11_10_check_digit(digits: list[int] | str) -> int:
    """ISO 7064 MOD 11,10 check digit (used by HR OIB and RS PIB)."""
    a = 10
    for d in digits:
        a = (a + int(d)) % 10 or 10
        a = (a * 2) % 11
    return (11 - a) % 10


def is_valid_oib(value: str) -> bool:
    """Croatian OIB: 11 digits, ISO 7064 MOD 11,10."""
    d = _digits(value, 11)
    return d is not None and iso7064_mod11_10_check_digit(d[:10]) == d[10]


def is_valid_rs_pib(value: str) -> bool:
    """Serbian PIB (tax ID): 9 digits, ISO 7064 MOD 11,10."""
    d = _digits(value, 9)
    return d is not None and iso7064_mod11_10_check_digit(d[:8]) == d[8]


def rs_mb_check_digit(first7: list[int] | str) -> int:
    """Serbian legal-entity MB check digit: mod 11, weights 2..7 cycling from the right
    (i.e. 2,7,6,5,4,3,2 left to right); 11 - r, with 10/11 -> 0.

    Verified against published MBs (Telekom Srbija 17162543, NIS 20084693, EPS 20053658). The
    10 -> 0 rule is the common convention and is not confirmed by an official spec.
    """
    weights = (2, 7, 6, 5, 4, 3, 2)
    k = 11 - sum(int(d) * w for d, w in zip(first7, weights, strict=True)) % 11
    return 0 if k > 9 else k


def is_valid_rs_mb(value: str) -> bool:
    """Serbian MB (matični broj) of a legal entity: 8 digits with a mod-11 check digit."""
    d = _digits(value, 8)
    return d is not None and rs_mb_check_digit(d[:7]) == d[7]


def jmbg_check_digit(first12: list[int] | str) -> int:
    """JMBG/EMŠO check digit: m = 11 - (sum of 7..2 weights mod 11); m in 10/11 -> 0."""
    weights = (7, 6, 5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    m = 11 - sum(int(d) * w for d, w in zip(first12, weights, strict=True)) % 11
    return 0 if m > 9 else m


def _jmbg_birth_date(value: str) -> date | None:
    day, month, yyy = int(value[0:2]), int(value[2:4]), int(value[4:7])
    year = 1000 + yyy if yyy >= 800 else 2000 + yyy  # 9xx -> 19xx, 0xx -> 20xx
    try:
        return date(year, month, day)
    except ValueError:
        return None


def is_valid_jmbg(value: str) -> bool:
    """JMBG (RS/ME/BA/MK, EMŠO in SI): 13 digits DDMMYYYRRBBBK, plausible birth date, mod-11 check."""
    d = _digits(value, 13)
    return d is not None and _jmbg_birth_date(value.strip()) is not None and jmbg_check_digit(d[:12]) == d[12]


# --- Bulgaria -----------------------------------------------------------------------------------


def bg_eik9_check_digit(first8: list[int] | str) -> int:
    """ЕИК/БУЛСТАТ 9-digit check digit: weights 1..8 mod 11; if 10, weights 3..10 mod 11; 10 -> 0."""
    d = [int(c) for c in first8]
    r = sum(w * x for w, x in zip(range(1, 9), d, strict=True)) % 11
    if r == 10:
        r = sum(w * x for w, x in zip(range(3, 11), d, strict=True)) % 11
    return r % 10


def bg_eik13_check_digit(first12: list[int] | str) -> int:
    """13-digit (branch) ЕИК check digit over digits 9-12: weights 2,7,3,5; if 10, 4,9,5,7; 10 -> 0."""
    d = [int(c) for c in first12][8:12]
    r = sum(w * x for w, x in zip((2, 7, 3, 5), d, strict=True)) % 11
    if r == 10:
        r = sum(w * x for w, x in zip((4, 9, 5, 7), d, strict=True)) % 11
    return r % 10


def is_valid_bg_eik(value: str) -> bool:
    """Bulgarian ЕИК / БУЛСТАТ (UIC) of a legal entity: 9 digits, or 13 for branches (the first 9
    being a valid ЕИК). Natural persons registered in BULSTAT use their 10-digit EGN instead."""
    s = value.strip()
    if (d := _digits(s, 9)) is not None:
        return any(d) and bg_eik9_check_digit(d[:8]) == d[8]
    if (d := _digits(s, 13)) is not None:
        return bg_eik9_check_digit(d[:8]) == d[8] and bg_eik13_check_digit(d[:12]) == d[12]
    return False


_EGN_WEIGHTS = (2, 4, 8, 5, 10, 9, 7, 3, 6)


def bg_egn_check_digit(first9: list[int] | str) -> int:
    """ЕГН check digit: weights 2,4,8,5,10,9,7,3,6 mod 11; 10 -> 0."""
    r = sum(w * int(x) for w, x in zip(_EGN_WEIGHTS, first9, strict=True)) % 11
    return 0 if r == 10 else r


def bg_egn_birth_date(value: str) -> date | None:
    """Birth date encoded in an ЕГН (YYMMDD; month +20 = 1800s, +40 = 2000s), or None."""
    s = value.strip()
    if _digits(s, 10) is None:
        return None
    yy, mm, dd = int(s[0:2]), int(s[2:4]), int(s[4:6])
    if 41 <= mm <= 52:
        year, month = 2000 + yy, mm - 40
    elif 21 <= mm <= 32:
        year, month = 1800 + yy, mm - 20
    else:
        year, month = 1900 + yy, mm
    try:
        return date(year, month, dd)
    except ValueError:
        return None


def is_valid_bg_egn(value: str) -> bool:
    """Bulgarian ЕГН (personal number): 10 digits YYMMDDRRSC, valid date, mod-11 check digit.
    The 9th digit is even for men, odd for women."""
    d = _digits(value, 10)
    return d is not None and bg_egn_birth_date(value) is not None and bg_egn_check_digit(d[:9]) == d[9]


# --- Greece -----------------------------------------------------------------------------------------


def gr_afm_check_digit(first8: list[int] | str) -> int:
    """ΑΦΜ check digit: sum(d[i] * 2**(8-i)) mod 11 mod 10."""
    return sum(int(x) * 2 ** (8 - i) for i, x in enumerate(first8)) % 11 % 10


def is_valid_gr_afm(value: str) -> bool:
    """Greek ΑΦΜ (tax ID, persons and companies): 9 digits (keep leading zeros), optional 'EL'/'GR'
    VAT prefix; all-zero is rejected."""
    s = value.strip().upper()
    if s[:2] in ("EL", "GR"):
        s = s[2:].strip()
    d = _digits(s, 9)
    return d is not None and any(d) and gr_afm_check_digit(d[:8]) == d[8]


# --- Romania ----------------------------------------------------------------------------------------

_CUI_KEY = (7, 5, 3, 2, 1, 7, 5, 3, 2)


def ro_cui_check_digit(body: list[int] | str) -> int:
    """CUI/CIF check digit: body right-aligned on key 753217532, sum * 10 mod 11, 10 -> 0."""
    digits = [int(c) for c in body]
    weights = _CUI_KEY[len(_CUI_KEY) - len(digits) :]
    r = sum(w * x for w, x in zip(weights, digits, strict=True)) * 10 % 11
    return 0 if r == 10 else r


def _strip_prefix(value: str, prefixes: tuple[str, ...]) -> str:
    s = value.strip()
    if s[:2].upper() in prefixes:
        s = s[2:].strip()
    return s


def is_valid_ro_cui(value: str) -> bool:
    """Romanian CUI/CIF (cod unic de înregistrare / cod fiscal): 2-10 digits, the last a check
    digit (key 753217532); an optional 'RO' VAT prefix is accepted."""
    s = _strip_prefix(value, ("RO",))
    if not (2 <= len(s) <= 10 and s.isascii() and s.isdigit()) or s[0] == "0":
        return False
    return ro_cui_check_digit(s[:-1]) == int(s[-1])


_CNP_WEIGHTS = (2, 7, 9, 1, 4, 6, 3, 5, 8, 2, 7, 9)
# County codes: 01-46 counties and Bucharest sectors, 47/48 (old Bucharest sectors 7-8), 51-52
# (Călărași, Giurgiu), 70 (any county, issued from 2024).
_CNP_COUNTIES = frozenset([*range(1, 49), 51, 52, 70])
_CNP_CENTURY = {1: 1900, 2: 1900, 3: 1800, 4: 1800, 5: 2000, 6: 2000}


def ro_cnp_check_digit(first12: list[int] | str) -> int:
    """CNP check digit: weights 279146358279 mod 11; 10 -> 1."""
    r = sum(w * int(x) for w, x in zip(_CNP_WEIGHTS, first12, strict=True)) % 11
    return 1 if r == 10 else r


def ro_cnp_birth_date(value: str) -> date | None:
    """Birth date of a CNP (S YY MM DD ...; S 1/2 = 1900s, 3/4 = 1800s, 5/6 = 2000s, 7/8/9 =
    residents/foreigners: the 1900s or 2000s date that is valid), or None."""
    s = value.strip()
    if _digits(s, 13) is None or s[0] == "0":
        return None
    sex, yy, mm, dd = int(s[0]), int(s[1:3]), int(s[3:5]), int(s[5:7])
    centuries = [_CNP_CENTURY[sex]] if sex in _CNP_CENTURY else [2000, 1900]
    for century in centuries:
        try:
            born = date(century + yy, mm, dd)
        except ValueError:
            return None
        if sex in _CNP_CENTURY or born <= date.today():
            return born
    return None


def is_valid_ro_cnp(value: str) -> bool:
    """Romanian CNP (personal numeric code): 13 digits S YY MM DD JJ NNN C with a valid sex/century
    digit, birth date, county code (01-48, 51, 52, 70) and the 279146358279 check digit."""
    d = _digits(value, 13)
    if d is None or ro_cnp_birth_date(value) is None:
        return False
    return int(value.strip()[7:9]) in _CNP_COUNTIES and ro_cnp_check_digit(d[:12]) == d[12]


# --- finders ----------------------------------------------------------------------------------------

# Contiguous 10/11/13-digit runs not glued to other digits, '+' or '+ ' (E.164 numbers).
_RUN_RE = re.compile(r"(?<![\d+])(?<!\+\s)(\d{13}|\d{11}|\d{10})(?!\d)")
_PHONE_LABEL_RE = re.compile(
    r"(?:tel|telefon|phone|fax|faks|mob|mobitel|mobile|mobil|gsm|тел|телефон|факс|моб|τηλ|τηλέφωνο|"
    r"τηλεφωνο|κιν|κινητό|κινητο|φαξ)\W{0,4}$",
    re.I,
)
_BASE_PERSONAL = frozenset({"OIB", "JMBG"})  # 11/13 digits with date + checksum: robust everywhere


def _personal_schemes(code: str) -> frozenset[str]:
    """OIB/JMBG always; EGN only for BG (or unknown), CNP only for RO (or unknown)."""
    extra = {"EGN"} if code in ("", "BG") else set()
    if code in ("", "RO"):
        extra.add("CNP")
    return _BASE_PERSONAL | extra


def _plausible_birth(born: date | None) -> bool:
    return born is not None and born.year >= 1900 and born <= date.today()


def find_personal_ids(text: str, *, country: str | None = None) -> list[IdMatch]:
    """Checksum-valid OIB (11), JMBG (13), BG EGN (10) and RO CNP (13) occurrences with spans.

    Ignores runs attached to '+' or directly after a phone label ('tel: ...', 'Τηλ.', 'mobil').
    EGN/CNP hits also need a birth date from 1900 up to today (the 1800s encodings are valid but
    collide with phone numbers). A 13-digit run valid as both JMBG and CNP is reported as JMBG
    unless country='RO'. OIB and JMBG are checked for every country; the collision-prone EGN is
    only checked for country='BG' and CNP for 'RO' (both when country is None). Pass the country
    when known: 10-digit Greek and Romanian phone numbers pass the EGN check now and then.
    Note that legal entities also have OIBs; callers decide whether a hit is personal from context.
    """
    code = (country or "").strip().upper()
    schemes = _personal_schemes(code)
    out: list[IdMatch] = []
    for m in _RUN_RE.finditer(text):
        value = m.group(1)
        if _PHONE_LABEL_RE.search(text, max(0, m.start() - 16), m.start()):
            continue
        kind: str | None = None
        if len(value) == 11 and "OIB" in schemes and is_valid_oib(value):
            kind = "OIB"
        elif len(value) == 10 and "EGN" in schemes and is_valid_bg_egn(value):
            kind = "EGN" if _plausible_birth(bg_egn_birth_date(value)) else None
        elif len(value) == 13:
            jmbg = "JMBG" in schemes and is_valid_jmbg(value)
            cnp = "CNP" in schemes and is_valid_ro_cnp(value) and _plausible_birth(ro_cnp_birth_date(value))
            if jmbg and cnp:
                kind = "CNP" if code == "RO" else "JMBG"
            elif jmbg or cnp:
                kind = "JMBG" if jmbg else "CNP"
        if kind:
            out.append(IdMatch(kind, value, m.span(1)))
    return out


_REGISTRY_RE = re.compile(
    r"\b(?P<label>OIB|PIB|ПИБ|MB|МБ|MBR|Mati[čc]ni\s+broj|Матични\s+број)\b\.?\s*(?:broj|број)?\s*[:#-]?\s*"
    r"(?P<value>\d{8,11})(?!\d)",
    re.I,
)
_LABEL_SCHEME: dict[str, tuple[RegistryScheme, int]] = {
    "oib": ("HR_OIB", 11),
    "pib": ("RS_PIB", 9),
    "пиб": ("RS_PIB", 9),
    "mb": ("RS_MB", 8),
    "мб": ("RS_MB", 8),
    "mbr": ("RS_MB", 8),
}
_VALIDATORS = {"HR_OIB": is_valid_oib, "RS_PIB": is_valid_rs_pib, "RS_MB": is_valid_rs_mb}

# BG / GR / RO labels. The label may be dotted ('Α.Φ.Μ.', 'C.U.I.'), the value may carry a VAT
# prefix ('EL094014201', 'RO 4905584'), and BG writes 'ЕИК/БУЛСТАТ' or 'ЕИК по БУЛСТАТ'.
_NEW_REGISTRY_RE = re.compile(
    r"(?<![\w.])(?:"
    r"(?P<bg>ЕИК(?:\s*(?:/|по)\s*БУЛСТАТ)?|БУЛСТАТ|EIK(?:\s*/\s*BULSTAT)?|BULSTAT|UIC)"
    r"|(?P<gr>Α\.?\s?Φ\.?\s?Μ\.?|AFM|A\.F\.M\.)"
    r"|(?P<ro>C\.?\s?U\.?\s?I\.?|C\.?\s?I\.?\s?F\.?|Cod\s+(?:unic\s+de\s+[îi]nregistrare|fiscal|"
    r"de\s+identificare\s+fiscal[ăa]|de\s+[îi]nregistrare\s+fiscal[ăa]))"
    r")(?![^\W\d_])\.?\s*(?:nr\.?|№|no\.?)?\s*[:#-]?\s*"
    r"(?P<prefix>EL|GR|RO)?\s?(?P<value>\d{2,13})(?!\d)",
    re.I,
)


def _new_registry_hit(m: re.Match[str]) -> IdMatch | None:
    value, prefix = m.group("value"), (m.group("prefix") or "").upper()
    if m.group("bg") and not prefix and len(value) in (9, 13) and is_valid_bg_eik(value):
        return IdMatch("BG_EIK", value, m.span("value"))
    if m.group("gr") and prefix in ("", "EL", "GR") and len(value) == 9 and is_valid_gr_afm(value):
        return IdMatch("GR_AFM", value, m.span("value"))
    if m.group("ro") and prefix in ("", "RO") and len(value) <= 10 and is_valid_ro_cui(value):
        return IdMatch("RO_CUI", value, m.span("value"))
    return None


def find_registry_ids(text: str) -> list[IdMatch]:
    """Labelled registry IDs that pass their checksum, in order of appearance.

    'OIB: ...', 'PIB 123...', 'Matični broj: ...' (HR_OIB, RS_PIB, RS_MB); 'ЕИК/БУЛСТАТ 000253021',
    'EIK 175643404' (BG_EIK, 9 or 13 digits); 'ΑΦΜ: 094014201', 'Α.Φ.Μ. EL094014201' (GR_AFM);
    'CUI: RO4905584', 'C.I.F. 4905584', 'Cod fiscal 4905584' (RO_CUI, VAT prefix dropped from the
    value). kind is the org_identifier scheme. An unlabelled run is never reported (too many
    collisions with phone numbers). RS_MB is reported for any valid labelled 8-digit MB; confirm the
    country from context. GR ΑΦΜ also belongs to natural persons (sole traders).
    """
    out: list[IdMatch] = []
    for m in _REGISTRY_RE.finditer(text):
        label = " ".join(m.group("label").lower().split())
        scheme, length = _LABEL_SCHEME.get(label, ("RS_MB", 8))  # 'matični broj' variants
        value = m.group("value")
        if len(value) == length and _VALIDATORS[scheme](value):
            out.append(IdMatch(scheme, value, m.span("value")))
    out.extend(hit for m in _NEW_REGISTRY_RE.finditer(text) if (hit := _new_registry_hit(m)))
    return sorted(out, key=lambda h: h.span)
