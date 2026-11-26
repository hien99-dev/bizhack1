"""Date extraction for Balkan event text (hr, sr/bs/cnr Latin+Cyrillic, sl, mk, sq, bg, el, ro,
hu, en) and Easter-based seasonal anchors.

Text is folded first (fold_ascii, lower case, final ς -> σ), so Cyrillic month names ('јун',
'декември', 'ноември') match their Latin forms and Greek ones are compared without accents.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from .text import fold_ascii

# Folded month names: nominative + genitive (hr/sr/sl) and definite (sq) forms, mk (= bg after
# folding: януари -> januari, май -> maj, юни -> juni), then English. Romanian, Hungarian and
# Greek (nominative, genitive, accusative, colloquial -ης/-η; Greeklish genitives) follow below.
_MONTH_NAMES: dict[int, str] = {
    1: "januar januara januari januarja janar janari janarit sijecanj sijecnja january jan",
    2: "februar februara februari februarja fevruari shkurt shkurti shkurtit veljaca veljace february feb",
    3: "mart marta marec marca mars marsi marsit ozujak ozujka march mar",
    4: "april aprila aprili prill prilli prillit travanj travnja apr",
    5: "maj maja maji majit svibanj svibnja may",
    6: "jun juna juni junij junija qershor qershori qershorit lipanj lipnja june",
    7: "jul jula juli julij julija korrik korriku korrikut srpanj srpnja july",
    8: "avgust avgusta august augusta gusht gushti gushtit kolovoz kolovoza aug avg",
    9: "septembar septembra september septemvri shtator shtatori shtatorit rujan rujna sep sept",
    10: "oktobar oktobra oktober oktomvri tetor tetori tetorit listopad listopada october oct okt",
    11: "novembar novembra november noemvri nentor nentori nentorit studeni studenoga studenog nov",
    12: "decembar decembra december dekemvri dhjetor dhjetori dhjetorit prosinac prosinca dec",
}
_MONTH_NAMES_MORE: dict[int, str] = {
    1: "ianuarie ian januar ιανουαριοσ ιανουαριου ιανουαριο γεναρησ γεναρη ιαν ianouariou ianouarios",
    2: "februarie febr februar fev fevr φεβρουαριοσ φεβρουαριου φεβρουαριο φλεβαρησ φλεβαρη φεβ "
    "fevrouariou fevrouarios",
    3: "martie mart marcius marc μαρτιοσ μαρτιου μαρτιο μαρτησ μαρτη μαρ martiou martios",
    4: "aprilie aprilis απριλιοσ απριλιου απριλιο απριλησ απριλη απρ apriliou aprilios",
    5: "mai majus μαιοσ μαιου μαιο μαησ μαη μαι maiou maios",
    6: "iunie iun junius ιουνιοσ ιουνιου ιουνιο ιουνησ ιουνη ιουν iouniou iounios",
    7: "iulie iul julius ιουλιοσ ιουλιου ιουλιο ιουλησ ιουλη ιουλ iouliou ioulios",
    8: "augusztus αυγουστοσ αυγουστου αυγουστο αυγ avgoustou avgoustos",
    9: "septembrie szeptember szept σεπτεμβριοσ σεπτεμβριου σεπτεμβριο σεπτεμβρησ σεπτεμβρη σεπ σεπτ "
    "septemvriou septemvrios",
    10: "octombrie οκτωβριοσ οκτωβριου οκτωβριο οκτωβρησ οκτωβρη οκτ oktovriou oktovrios",
    11: "noiembrie noi noe noem νοεμβριοσ νοεμβριου νοεμβριο νοεμβρησ νοεμβρη νοε noemvriou noemvrios",
    12: "decembrie dek δεκεμβριοσ δεκεμβριου δεκεμβριο δεκεμβρησ δεκεμβρη δεκ dekemvriou dekemvrios",
}
_MONTHS: dict[str, int] = {
    name: m
    for table in (_MONTH_NAMES, _MONTH_NAMES_MORE)
    for m, names in table.items()
    for name in names.split()
}
_ENGLISH = frozenset(
    {
        "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
        "november", "december", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct",
        "nov", "dec"
    }
)  # fmt: skip
# Bare abbreviations ('1 nov', 'Jan 15') are ambiguous with words/names: they need a dot or a year.
# Romanian 'noi' (= we/new) and 'mai' (= more) are handled the same way / by _RO_MAI_WORDS.
_ABBREVIATIONS = frozenset(
    [
        "jan", "feb", "mar", "apr", "aug", "avg", "sep", "sept", "oct", "okt", "nov", "dec",
        "ian", "febr", "fev", "fevr", "mart", "iun", "iul", "noi", "noe", "noem", "dek", "marc", "szept",
        "ιαν", "φεβ", "μαρ", "απρ", "μαι", "ιουν", "ιουλ", "αυγ", "σεπ", "σεπτ", "οκτ", "νοε", "δεκ",
    ]
)  # fmt: skip
# '2 mai mulți copii' = 'two more children', not 2 May.
_RO_MAI_WORDS = re.compile(
    r"\s+(?:mult|multe|multi|multa|putin|putine|putini|bine|mare|mari|mic|mici|ales|tarziu|devreme|des|"
    r"rar|usor|greu|repede|departe|aproape|jos|sus|tare|frumos|frumoase|noi|vechi|buna|bun|buni|bune)\b"
)
_ROMAN_NUMERALS = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")
_ROMAN = {numeral: month for month, numeral in enumerate(_ROMAN_NUMERALS, start=1)}

_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))
_EN_ALT = "|".join(sorted(_ENGLISH, key=len, reverse=True))
_ROMAN_ALT = "|".join(sorted(_ROMAN, key=len, reverse=True))
# Day with ordinal suffix: '15.', '15th', Greek '1η', Bulgarian '1-ви' / '2-ри' / '3-ти' / '7-ми'.
_DAY = r"\d{1,2}(?:\.|st|nd|rd|th|ης|η|-?(?:vi|ri|ti|mi))?"
_DAY_SEP = (
    r"\s*(?:-|–|—|,|/|&|\bi\b|\bdo\b|\band\b|\bdhe\b|\bin\b|\bsi\b|\bes\b|\bpana\s+la\b|"
    r"\bκαι\b|\bεωσ\b|\bωσ\b|\bμεχρι\b)\s*"
)
_LETTER = r"[a-zα-ω]"

_DATE_RE = re.compile(
    r"(?<![\d.])(?P<iy>\d{4})-(?P<im>\d{1,2})-(?P<id>\d{1,2})(?!\d)"
    # Hungarian year-first: '2026. november 28.', '2026. nov. 28.', '2026. 11. 28.'
    rf"|(?<![\d.])(?P<hy>\d{{4}})\.\s*(?:(?P<hm>{_MONTH_ALT})(?!{_LETTER})(?P<hdot>\.)?|(?P<hn>\d{{1,2}})\.)"
    r"\s*(?P<hd>\d{1,2})\.?(?!\d)"
    r"|(?<![\d.])(?P<nd>\d{1,2})(?P<sep>[./-])\s*(?P<nm>\d{1,2})(?P=sep)\s*(?P<ny>\d{4})(?!\d)"
    rf"|(?<![\d.])(?P<rd>\d{{1,2}})\.\s*(?P<rm>{_ROMAN_ALT})\.?\s*(?P<ry>\d{{4}})(?!\d)"
    rf"|(?<![\d.])(?P<days>{_DAY}(?:{_DAY_SEP}{_DAY})*)\s*(?:of\s+)?(?P<mn>{_MONTH_ALT})(?!{_LETTER})(?P<mdot>\.)?"
    r"(?:\s*,?\s*(?P<my>\d{4})(?!\d))?"
    rf"|(?<!{_LETTER})(?P<em>{_EN_ALT})(?!{_LETTER})(?P<edot>\.)?\s+(?P<ed>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)"
    r"(?:\s*,?\s*(?P<ey>\d{4})(?!\d))?"
)
_DAY_NUM_RE = re.compile(r"\d{1,2}")


def _ambiguous(name: str, dot: str | None, year: str | None) -> bool:
    return name in _ABBREVIATIONS and not dot and not year


def _make(year: int, month: int, day: int) -> date | None:
    if not 1900 <= year <= 2100:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _nearest(month: int, day: int, ref: date) -> date | None:
    """Year-less date: the candidate closest to ref (ties go to the future one)."""
    cands = [d for y in (ref.year - 1, ref.year, ref.year + 1) if (d := _make(y, month, day))]
    return min(cands, key=lambda d: (abs((d - ref).days), d < ref)) if cands else None


def _resolve(year: str | None, month: int, day: int, ref: date) -> date | None:
    return _make(int(year), month, day) if year else _nearest(month, day, ref)


# Cyrillic І/Х typed as Roman numerals ('15.ІХ.1903', 'ХІ'): made Latin before folding (Х -> h).
_CYR_ROMAN_RE = re.compile(r"(?<=\d\.)(\s*)([IVXІХ]{1,4})(?=\.?\s*\d{4})")
_CYR_ROMAN = str.maketrans({"І": "I", "Х": "X"})


def _fold(text: str) -> str:
    text = _CYR_ROMAN_RE.sub(lambda m: m.group(1) + m.group(2).translate(_CYR_ROMAN), text)
    return fold_ascii(text).lower().replace("ς", "σ")


def parse_dates(text: str, ref_date: date) -> list[date]:
    """Dates mentioned in text, unique, in order of first appearance.

    Handles '15. lipnja 2026.', '15. lipanj 2026', '15.06.2026', '15. 6. 2026.', '2026-06-15',
    '15. VI. 2026.', '15. јун 2026.', '15 qershor 2026', 'June 15, 2026', '15th June 2026' and day
    lists/ranges before a month ('15. i 16. lipnja', '15.-17. oktobra' -> both endpoints).
    Bulgarian '25 ноември 2026 г.', '1-ви юни', '25.ХІ.2026 г.' (Cyrillic numerals); Greek
    '13 Δεκεμβρίου 2026', '1η Μαΐου', 'ΣΑΒΒΑΤΟ 13 ΔΕΚΕΜΒΡΙΟΥ', colloquial '5 Γενάρη', '15 Αύγουστο',
    '20 και 21 Δεκεμβρίου'; Romanian '28 noiembrie 2026', '1 iun. 2026', '5 și 6 decembrie';
    Hungarian '2026. november 28.'. A missing year resolves to the occurrence nearest ref_date.
    Numeric dates are read day-first (except year-first ISO and Hungarian forms).
    """
    folded = _fold(text)
    found: list[date] = []
    for m in _DATE_RE.finditer(folded):
        g = m.groupdict()
        if g["iy"]:
            dates = [_make(int(g["iy"]), int(g["im"]), int(g["id"]))]
        elif g["hy"]:
            if g["hm"] and _ambiguous(g["hm"], g["hdot"], g["hy"]):
                continue
            month = _MONTHS[g["hm"]] if g["hm"] else int(g["hn"])
            dates = [_make(int(g["hy"]), month, int(g["hd"]))]
        elif g["nd"]:
            dates = [_make(int(g["ny"]), int(g["nm"]), int(g["nd"]))]
        elif g["rd"]:
            dates = [_make(int(g["ry"]), _ROMAN[g["rm"]], int(g["rd"]))]
        elif g["mn"]:
            if _ambiguous(g["mn"], g["mdot"], g["my"]):
                continue
            if g["mn"] == "mai" and not g["my"] and _RO_MAI_WORDS.match(folded, m.end("mn")):
                continue
            month = _MONTHS[g["mn"]]
            dates = [_resolve(g["my"], month, int(d), ref_date) for d in _DAY_NUM_RE.findall(g["days"])]
        else:
            if _ambiguous(g["em"], g["edot"], g["ey"]):
                continue
            dates = [_resolve(g["ey"], _MONTHS[g["em"]], int(g["ed"]), ref_date)]
        found.extend(d for d in dates if d)
    return list(dict.fromkeys(found))


# --- Easter-based seasonal anchors ------------------------------------------------------------------


def western_easter(year: int) -> date:
    """Gregorian (Catholic/Protestant) Easter Sunday, Meeus/Jones/Butcher algorithm (2026-04-05)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return date(year, month, day + 1)


def orthodox_easter(year: int) -> date:
    """Orthodox Easter Sunday as a Gregorian date (Meeus Julian algorithm plus the Julian-Gregorian
    offset): 2026-04-12, 2027-05-02, 2028-04-16. Used by BG, GR, RO, RS, MK, ME and BA Orthodox."""
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    julian_offset = year // 100 - year // 400 - 2  # 13 days for 1900-2099
    return date(year, month, day + 1) + timedelta(days=julian_offset)


# Offsets from Easter Sunday of the moveable feasts that anchor kids' and family events.
_FEAST_OFFSETS: dict[str, int] = {
    "tsiknopempti": -59,  # Τσικνοπέμπτη (Greek carnival Thursday)
    "clean_monday": -48,  # Καθαρά Δευτέρα / Чист понеделник (end of carnival, kite flying in GR)
    "lazarus_saturday": -8,  # Лазаровден (BG lazarki)
    "palm_sunday": -7,  # Цветница / Florii / Κυριακή των Βαΐων
    "good_friday": -2,
    "easter": 0,
    "easter_monday": 1,
    "pentecost": 49,  # Петдесетница / Rusalii / Πεντηκοστή
    "whit_monday": 50,  # Αγίου Πνεύματος (school holiday in GR)
}


def moveable_feasts(year: int, *, orthodox: bool = True) -> dict[str, date]:
    """Easter-relative feasts for a year (Orthodox by default): 'clean_monday' 2027-03-15,
    'tsiknopempti' 2027-03-04, 'palm_sunday', 'easter', 'pentecost', ..."""
    easter = orthodox_easter(year) if orthodox else western_easter(year)
    return {name: easter + timedelta(days=off) for name, off in _FEAST_OFFSETS.items()}
