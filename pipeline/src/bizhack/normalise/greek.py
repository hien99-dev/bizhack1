"""Greek: ELOT 743 transcription, Greeklish variants and legacy-charset repair.

Hand-written tables (unidecode/anyascii are wrong for Modern Greek: Χρήστος -> 'Khrestos',
Παπαδόπουλος -> 'Papadopoylos'). The transliteration is ELOT 743 Type 2 (= ISO 843 transcription,
the passport standard): γκ is 'gk' in every position (the 'ng' reading is BGN/PCGN), μπ is 'b'
word-initially and 'mp' elsewhere, αυ/ευ/ηυ are av/ev/iv before vowels and voiced consonants and
af/ef/if before voiceless consonants and at word end. Digraphs are resolved on the decomposed
text BEFORE diacritics are dropped, so a diaeresis (or an accent on the first vowel) blocks them:
αυ -> av/af but αϋ -> ay, ου -> ou but οϋ -> oy.
"""

from __future__ import annotations

import itertools
import unicodedata
from dataclasses import dataclass

import regex

from .homoglyphs import repair_homoglyphs

_BASE: dict[str, str] = {
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "i", "θ": "th", "ι": "i", "κ": "k",
    "λ": "l", "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t",
    "υ": "y", "φ": "f", "χ": "ch", "ψ": "ps", "ω": "o",
    # symbol / archaic variants of the same letters
    "ϐ": "v", "ϑ": "th", "ϕ": "f", "ϖ": "p", "ϰ": "k", "ϱ": "r", "ϲ": "s", "ϵ": "e", "ϳ": "j",
}  # fmt: skip
_UPPER_SPECIAL = {"ϴ": "θ", "Ϲ": "ϲ", "Ϳ": "ϳ"}
_VOWELS = frozenset("αεηιουω")
_VOICED = frozenset("βγδζλμνρ")
_DIAERESIS = "̈"
_ACCENTS = frozenset("́̀͂")  # tonos/oxia, varia, perispomeni
_GREEK_RE = regex.compile(r"\p{Script=Greek}")
_GREEK_LETTER_RE = regex.compile(r"[\p{Script=Greek}&&\p{L}]", flags=regex.V1)


@dataclass(slots=True)
class _Letter:
    base: str  # lower-case Greek base letter
    upper: bool
    diaeresis: bool
    accent: bool


type _Unit = _Letter | str  # a Greek letter, or a run of other text (kept verbatim)


def _greek_base(ch: str) -> str | None:
    low = _UPPER_SPECIAL.get(ch) or ch.lower()
    return low if low in _BASE else None


def _units(text: str) -> list[_Unit]:
    """NFD text split into Greek letters (with their mark flags) and verbatim non-Greek runs."""
    s = unicodedata.normalize("NFD", text)
    out: list[_Unit] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        base = _greek_base(ch)
        if base is None:
            j = i + 1
            while j < n and unicodedata.combining(s[j]):
                j += 1
            if out and isinstance(out[-1], str):
                out[-1] += s[i:j]
            else:
                out.append(s[i:j])
            i = j
            continue
        j = i + 1
        marks = ""
        while j < n and unicodedata.combining(s[j]):
            marks += s[j]
            j += 1
        upper = ch != base and ch.isupper()
        out.append(_Letter(base, upper, _DIAERESIS in marks, bool(_ACCENTS & set(marks))))
        i = j
    return out


def _is_letter_unit(u: _Unit | None) -> bool:
    """True when u is (or ends with) a letter, ignoring trailing combining marks."""
    if u is None or isinstance(u, _Letter):
        return u is not None
    base = u.rstrip("".join(c for c in set(u) if unicodedata.combining(c)))
    return base[-1:].isalpha()


def _upper_at(units: list[_Unit], k: int, *, first: bool) -> bool | None:
    """Case of the letter at units[k] (first/last char of a text run); None when it is no letter."""
    if not 0 <= k < len(units):
        return None
    u = units[k]
    if isinstance(u, _Letter):
        return u.upper
    edge = u[:1] if first else u[-1:]
    return edge.isupper() if edge.isalpha() else None


def _cased(out: str, letters: list[_Letter], units: list[_Unit], start: int, end: int) -> str:
    if not letters[0].upper:
        return out
    if len(out) == 1:
        return out.upper()
    if len(letters) > 1:
        return out.upper() if letters[1].upper else out[0].upper() + out[1:]
    nxt = _upper_at(units, end, first=True)
    prv = _upper_at(units, start - 1, first=False)
    if nxt or (prv and nxt is not False):
        return out.upper()
    return out[0].upper() + out[1:]


type _Choice = tuple[str, tuple[str, ...]]  # (axis key, options; options[0] is ELOT)


def _scan(text: str) -> tuple[list[_Unit], list[tuple[int, int, _Choice | str]]]:
    """Units plus (start, end, choice-or-literal) spans covering every Greek letter."""
    units = _units(repair_homoglyphs(unicodedata.normalize("NFC", text)))
    spans: list[tuple[int, int, _Choice | str]] = []
    i = 0
    while i < len(units):
        u = units[i]
        if not isinstance(u, _Letter):
            i += 1
            continue
        nxt = units[i + 1] if i + 1 < len(units) and isinstance(units[i + 1], _Letter) else None
        after = units[i + 2] if i + 2 < len(units) and isinstance(units[i + 2], _Letter) else None
        word_start = not _is_letter_unit(units[i - 1] if i else None)
        b, nb = u.base, nxt.base if isinstance(nxt, _Letter) else ""
        free = isinstance(nxt, _Letter) and not nxt.diaeresis and not u.accent
        if nb == "υ" and free and b in "αεη":
            voiced = isinstance(after, _Letter) and (after.base in _VOWELS or after.base in _VOICED)
            head = _BASE[b]
            spans.append((i, i + 2, ("Vυ", (head + ("v" if voiced else "f"), head + "u"))))
            i += 2
            continue
        pair = b + nb
        two: _Choice | None = None
        if pair == "ου" and free:
            two = ("ου", ("ou", "u"))
        elif pair == "ει" and free:
            two = ("ει", ("ei", "i"))
        elif pair == "οι" and free:
            two = ("οι", ("oi", "i"))
        elif pair == "αι" and free:
            two = ("αι", ("ai", "e"))
        elif pair == "γγ":
            two = ("γγ", ("ng", "gg"))
        elif pair == "γκ":
            two = ("γκ", ("gk", "g", "ng"))
        elif pair == "γξ":
            two = ("γξ", ("nx", "gx", "nks"))
        elif pair == "γχ":
            two = ("γχ", ("nch", "nx", "nh"))
        elif pair == "μπ":
            two = ("μπ", ("b", "mp")) if word_start else ("μπ", ("mp", "b"))
        elif pair == "ντ":
            two = ("ντ", ("nt", "d"))
        if two is not None:
            spans.append((i, i + 2, two))
            i += 2
            continue
        spans.append((i, i + 1, _SINGLE_CHOICES.get(b) or _BASE[b]))
        i += 1
    return units, spans


_SINGLE_CHOICES: dict[str, _Choice] = {
    "θ": ("θ", ("th", "8", "u")),
    "χ": ("χ", ("ch", "x", "h")),
    "ψ": ("ψ", ("ps",)),
    "ω": ("ω", ("o", "w")),
    "η": ("η", ("i", "h")),
    "υ": ("υ", ("y", "i", "u")),
    "β": ("β", ("v", "b")),
    "ξ": ("ξ", ("x", "ks", "3")),
}


def _render(units: list[_Unit], spans: list[tuple[int, int, _Choice | str]], pick: dict[str, int]) -> str:
    out: list[str] = []
    pos = 0
    for start, end, choice in spans:
        out.extend(u for u in units[pos:start] if isinstance(u, str))
        if isinstance(choice, str):
            latin = choice
        else:
            axis, options = choice
            latin = options[min(pick.get(axis, 0), len(options) - 1)]
        letters = [u for u in units[start:end] if isinstance(u, _Letter)]
        out.append(_cased(latin, letters, units, start, end) if latin else "")
        pos = end
    out.extend(u for u in units[pos:] if isinstance(u, str))
    return unicodedata.normalize("NFC", "".join(out))


def greek_to_latin(text: str) -> str:
    """ELOT 743 (Type 2) transcription of the Greek letters in text; everything else is kept.

    'Γεώργιος Παπαδόπουλος' -> 'Georgios Papadopoulos', 'Ευάγγελος' -> 'Evangelos',
    'Αύγουστος' -> 'Avgoustos', 'Ζαγκόρι' -> 'Zagkori', 'Μπάμπης' -> 'Bampis', 'ΘΕΣΣΑΛΟΝΙΚΗ' ->
    'THESSALONIKI'. Latin homoglyphs inside Greek words are repaired first ('KΔΑΠ' -> 'KDAP').
    Accents, diaeresis and polytonic marks are dropped after the digraph rules have used them.
    """
    if not _GREEK_RE.search(text):
        return text
    units, spans = _scan(text)
    return _render(units, spans, {})


def has_greek(text: str) -> bool:
    """True when text contains at least one Greek letter."""
    return _GREEK_LETTER_RE.search(text) is not None


def greeklish_variants(text: str, *, limit: int = 32) -> list[str]:
    """Lower-case Latin spellings of Greek text: ELOT first, then informal 'Greeklish' forms.

    Each spelling axis is switched consistently across the whole text (θ th|8|u, χ ch|x|h, ω o|w,
    η i|h, υ y|i|u, ου ou|u, ει ei|i, οι oi|i, αι ai|e, β v|b, ξ x|ks|3, μπ b|mp, ντ nt|d,
    γκ gk|g|ng, γγ ng|gg, αυ/ευ/ηυ av|au ...), fewest switched axes first, so
    'Χρήστος' -> ['christos', 'xristos', 'hristos', 'chrhstos', 'christos'...]. Output is a
    normalise_for_match-style key (punctuation -> space). Text without Greek yields one element.
    """
    from .text import normalise_for_match  # local import: text imports this module

    if not has_greek(text):
        key = normalise_for_match(text)
        return [key] if key else []
    units, spans = _scan(text)
    axes: dict[str, int] = {}
    for _, _, choice in spans:
        if not isinstance(choice, str) and len(choice[1]) > 1:
            axes[choice[0]] = max(axes.get(choice[0], 0), len(choice[1]))
    names = list(axes)
    out: dict[str, None] = {}
    budget = 8 * limit + 64  # renders, so duplicate-heavy inputs cannot loop for long
    for size in range(len(names) + 1):
        for combo in itertools.combinations(names, size):
            for picks in itertools.product(*(range(1, axes[a]) for a in combo)):
                key = normalise_for_match(_render(units, spans, dict(zip(combo, picks, strict=True))))
                if key:
                    out.setdefault(key)
                budget -= 1
                if len(out) >= limit or budget <= 0:
                    return list(out)
    return list(out)


# --- legacy charsets -------------------------------------------------------------------------------

_LEGACY = ("cp1253", "iso8859_7")
_C1_RE = regex.compile(r"[\x80-\x9f�]")
_ODD_RE = regex.compile(r"[¶’‘΅]")


def _greek_score(s: str) -> int:
    greek = len(_GREEK_LETTER_RE.findall(s))
    odd = sum(
        1
        for m in _ODD_RE.finditer(s)
        if (m.start() + 1 < len(s) and _GREEK_LETTER_RE.match(s[m.start() + 1]))
        or (m.start() > 0 and _GREEK_LETTER_RE.match(s[m.start() - 1]))
    )
    return greek - 5 * len(_C1_RE.findall(s)) - 3 * odd


def _decode_bytes(data: bytes) -> str:
    try:
        return unicodedata.normalize("NFC", data.decode("utf-8"))
    except UnicodeDecodeError:
        pass
    cands = [data.decode(enc, errors="replace") for enc in _LEGACY]
    best = max(cands, key=_greek_score)  # ties keep cp1253 (listed first)
    return unicodedata.normalize("NFC", best)


_WORD_RE = regex.compile(r"[^\W\d_]+")


def _looks_like_greek_mojibake(original: str, candidate: str) -> bool:
    words = [w for w in _WORD_RE.findall(original) if not w.isascii() and len(w) > 1]
    if not words:
        return False
    pure = sum(1 for w in words if not any(c.isascii() for c in w))
    letters = [c for c in candidate if c.isalpha()]
    greek = sum(1 for c in letters if _GREEK_LETTER_RE.match(c))
    return pure / len(words) >= 0.8 and greek * 2 >= len(letters) and "�" not in candidate


def _to_bytes(text: str) -> bytes | None:
    for enc in ("cp1252", "latin-1"):
        try:
            return text.encode(enc)
        except UnicodeEncodeError:
            continue
    return None


def decode_legacy_greek(data: bytes | str) -> str:
    """Decode Greek from UTF-8 / Windows-1253 / ISO-8859-7, or repair it after a wrong decode.

    bytes: UTF-8 when valid, else whichever of cp1253 and ISO-8859-7 reads as more plausible
    Greek (they differ mainly in Ά: 0xA2 vs 0xB6). str: text that already contains Greek is
    returned NFC-normalised; otherwise mojibake from Greek bytes read as cp1252/Latin-1
    ('ÅëëÜäá' -> 'Ελλάδα', 'Î•Î»Î»Î¬Î´Î±' -> 'Ελλάδα') is repaired. Ordinary Latin text
    ('Café', 'été') is returned unchanged.
    """
    if isinstance(data, bytes | bytearray):
        return _decode_bytes(bytes(data))
    text = unicodedata.normalize("NFC", data)
    if text.isascii() or has_greek(text):
        return text
    raw = _to_bytes(text)
    if raw is None:
        return text
    try:
        utf = raw.decode("utf-8")
    except UnicodeDecodeError:
        utf = None
    if utf is not None and has_greek(utf):
        return unicodedata.normalize("NFC", utf)
    legacy = _decode_bytes(raw)
    return legacy if _looks_like_greek_mojibake(text, legacy) else text
