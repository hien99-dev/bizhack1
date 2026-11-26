"""Mixed-script homoglyph repair (Latin K in Greek 'KΔΑΠ', Cyrillic О in Latin 'Оsnovna').

Repair is token-local and length-preserving: every replaced code point becomes exactly one code
point, so offsets into the repaired string are offsets into the original. A token is a run of
letters and combining marks; only tokens mixing Latin with Greek (or, opt-in, Cyrillic) change.
"""

from __future__ import annotations

import regex

# Latin <-> Greek look-alikes (capitals plus the lower-case pairs that are confused in practice).
_LAT_TO_GRK = {
    "A": "Α", "B": "Β", "E": "Ε", "Z": "Ζ", "H": "Η", "I": "Ι", "K": "Κ", "M": "Μ", "N": "Ν", "O": "Ο",
    "P": "Ρ", "T": "Τ", "Y": "Υ", "X": "Χ",
    "a": "α", "o": "ο", "v": "ν", "p": "ρ", "k": "κ", "i": "ι", "u": "υ", "x": "χ",
}  # fmt: skip
_GRK_TO_LAT = {g: lat for lat, g in _LAT_TO_GRK.items()}

# Latin <-> Cyrillic look-alikes. Ѕ/s is deliberately absent (Macedonian ѕ folds to 'dz').
_LAT_TO_CYR = {
    "A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "K": "К", "M": "М", "O": "О", "P": "Р", "T": "Т",
    "X": "Х", "Y": "У", "J": "Ј",
    "a": "а", "c": "с", "e": "е", "o": "о", "p": "р", "x": "х", "y": "у", "j": "ј",
}  # fmt: skip
_CYR_TO_LAT = {c: lat for lat, c in _LAT_TO_CYR.items()}

_TOKEN_RE = regex.compile(r"[\p{L}\p{M}]+")
_GREEK_RE = regex.compile(r"\p{Script=Greek}")
_CYR_RE = regex.compile(r"\p{Script=Cyrillic}")
_LATIN_LETTER_RE = regex.compile(r"[\p{Script=Latin}&&\p{L}]", flags=regex.V1)


def _script_letters(token: str, script_re: regex.Pattern[str]) -> tuple[list[str], list[str]]:
    other = [c for c in token if script_re.match(c) and c.isalpha()]
    latin = [c for c in token if _LATIN_LETTER_RE.match(c)]
    return other, latin


def _decide(other: list[str], latin: list[str], lat_map: dict[str, str], back: dict[str, str]) -> str:
    """'other' (convert Latin -> other script), 'latin' (convert other -> Latin) or '' (leave)."""
    if not other or not latin:
        return ""
    latin_ambiguous = all(c in lat_map for c in latin)
    other_ambiguous = all(c in back for c in other)
    if latin_ambiguous and not other_ambiguous:
        return "other"
    if other_ambiguous and not latin_ambiguous:
        return "latin"
    if latin_ambiguous and other_ambiguous and len(other) != len(latin):
        return "other" if len(other) > len(latin) else "latin"
    return ""


def _repair_token(
    token: str, script_re: regex.Pattern[str], lat_map: dict[str, str], back: dict[str, str]
) -> str:
    other, latin = _script_letters(token, script_re)
    decision = _decide(other, latin, lat_map, back)
    if decision == "other":
        return "".join(lat_map.get(c, c) for c in token)
    if decision == "latin":
        return "".join(back.get(c, c) if script_re.match(c) else c for c in token)
    return token


def repair_homoglyphs(text: str, *, greek: bool = True, cyrillic: bool = False) -> str:
    """Replace look-alike letters inside mixed-script tokens with the token's own script.

    A token whose Latin letters all have Greek twins and that contains a distinctively Greek
    letter becomes Greek ('KΔΑΠ' with Latin K -> 'ΚΔΑΠ'); the reverse turns Greek twins in a Latin
    token into Latin ('Ηotel' -> 'Hotel'). When every letter is ambiguous the majority script wins
    and ties are left alone. cyrillic=True applies the same rule to Latin/Cyrillic tokens ('Cофия'
    with Latin C -> 'София'); it is off by default so Serbian/Macedonian folding is unchanged.
    Pure-script tokens are never touched; output length equals input length.
    """
    if text.isascii():
        return text
    do_greek = greek and _GREEK_RE.search(text) is not None
    do_cyr = cyrillic and _CYR_RE.search(text) is not None
    if not (do_greek or do_cyr):
        return text

    def fix(m: regex.Match[str]) -> str:
        token = m.group()
        if do_greek:
            token = _repair_token(token, _GREEK_RE, _LAT_TO_GRK, _GRK_TO_LAT)
        if do_cyr:
            token = _repair_token(token, _CYR_RE, _LAT_TO_CYR, _CYR_TO_LAT)
        return token

    return _TOKEN_RE.sub(fix, text)
