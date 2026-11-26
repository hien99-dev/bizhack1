"""Script detection, transliteration and ASCII folding for Balkan text (11 country packs).

Cyrillic: cyrtranslit's Serbian/Montenegrin/Macedonian tables (never Unidecode, whose
Russian-centric tables give Ц->Ts and đ->d) and a hand-written Bulgarian Streamlined 2009 table.
Greek: hand-written ELOT 743 (see greek.py). Romanian: every ș/ț encoding (see romanian.py).

Two kinds of keys:
- normalise_for_match / fold_ascii: a per-character fold, identical for every country, used for
  lexicon matching (lexicon.align reproduces it one grapheme cluster at a time, so it must not
  depend on neighbouring letters). Greek stays Greek (accents dropped, final ς -> σ). Cyrillic
  uses the Serbian-style letters for the shared alphabet (ж->z, ц->c, ч->c, ш->s); the
  Bulgarian-only letters fold as ъ->a, щ->st (ш+т), й->j, ю->ju, я->ja, ь->'' — so the same
  Bulgarian term folds the same way in lexicons and documents ('читалище' -> 'citaliste',
  'център' -> 'centar'), and Serbian/Macedonian folds are unchanged.
- to_latin / name keys: language-aware romanisation (Streamlined for 'bg', ELOT for Greek).
"""

from __future__ import annotations

import unicodedata
from functools import cache
from typing import Literal

import cyrtranslit
import regex
from cyrtranslit.mapping import TRANSLIT_DICT

from .bulgarian import bg_to_latin, is_bulgarian_cyrillic
from .greek import greek_to_latin
from .homoglyphs import repair_homoglyphs
from .romanian import compose_stray_cedilla, display_ro

Script = Literal["Cyrl", "Latn", "Grek", "mixed", "none"]
Lang = Literal["sr", "me", "mk", "bg", "el", "ro"]
DjMode = Literal["dj", "d"]
GreekMode = Literal["keep", "elot"]

LANGS: tuple[str, ...] = ("sr", "me", "mk", "bg", "el", "ro")
CYRTRANSLIT_LANGS: tuple[str, ...] = ("sr", "me", "mk")
DJ_MODES: tuple[str, ...] = ("dj", "d")
GREEK_MODES: tuple[str, ...] = ("keep", "elot")

_CYR_RE = regex.compile(r"\p{Script=Cyrillic}")
_GREEK_RE = regex.compile(r"\p{Script=Greek}")
_CYR_LETTER_RE = regex.compile(r"[\p{Script=Cyrillic}&&\p{L}]", flags=regex.V1)
_LAT_LETTER_RE = regex.compile(r"[\p{Script=Latin}&&\p{L}]", flags=regex.V1)
_GRK_LETTER_RE = regex.compile(r"[\p{Script=Greek}&&\p{L}]", flags=regex.V1)
_STRIP_RE = regex.compile(r"[\p{Mn}\p{Me}\p{Cf}]+")
_INTRA_RE = regex.compile(r"(?<=[\p{L}\p{N}])[-'\u2010\u2011`](?=[\p{L}\p{N}])")
_NONWORD_RE = regex.compile(r"[^\p{L}\p{N}]+")

# Macedonian ISO 9 letters (cyrtranslit output) -> official ASCII digraphs.
_MK_DIGRAPHS = {"Ǵ": "Gj", "ǵ": "gj", "Ḱ": "Kj", "ḱ": "kj"}
_MK_CYR_DIGRAPHS = {"Ѓ": "Gj", "ѓ": "gj", "Ќ": "Kj", "ќ": "kj"}
_MK_DIGRAPH_TABLE = str.maketrans(_MK_DIGRAPHS)

# Best-effort fallback for non-BCMS Cyrillic letters (Russian/Ukrainian text on coastal sites;
# Bulgarian text detected by is_bulgarian_cyrillic uses the Streamlined table instead).
_EXTRA_CYR = {
    "Й": "J", "й": "j", "Я": "Ja", "я": "ja", "Ю": "Ju", "ю": "ju", "Ё": "Jo", "ё": "jo",
    "Щ": "Šč", "щ": "šč", "Ъ": "", "ъ": "", "Ы": "Y", "ы": "y", "Ь": "", "ь": "",
    "Э": "E", "э": "e", "Є": "Je", "є": "je", "І": "I", "і": "i", "Ї": "Ji", "ї": "ji",
    "Ґ": "G", "ґ": "g", "Ў": "U", "ў": "u",
}  # fmt: skip

# Latin letters that NFKD does not decompose to ASCII. Ð/ð (U+00D0/U+00F0) are treated as Đ/đ:
# Ð is the usual stand-in for capital Đ and ð is the classic cp1250/cp1252 mojibake of đ.
_LATIN_SPECIAL = {
    "ß": "ss", "Æ": "Ae", "æ": "ae", "Œ": "Oe", "œ": "oe", "Ø": "O", "ø": "o", "Ł": "L", "ł": "l",
    "Þ": "Th", "þ": "th", "ı": "i", **_MK_DIGRAPHS,
    # typographic quotes/apostrophes -> ASCII (dashes are left alone: '5–12' is not a hyphenated word)
    "ʼ": "'", "’": "'", "‘": "'", "‚": "'", "‛": "'", "“": '"', "”": '"', "„": '"', "‟": '"',
    "«": '"', "»": '"', "‹": "'", "›": "'",
}  # fmt: skip
# Bulgarian-only letters in the per-character fold (see module docstring): ъ is a vowel in BG,
# щ is ш+т; ш already folds to s, so щ -> st keeps the fold internally consistent.
_BG_FOLD = {"Ъ": "A", "ъ": "a", "Щ": "St", "щ": "st"}
_DJ_FOLD = {
    "dj": {"Đ": "Dj", "đ": "dj", "Ð": "Dj", "ð": "dj"},
    "d": {"Đ": "D", "đ": "d", "Ð": "D", "ð": "d"},
}


def _check_dj_mode(dj_mode: str) -> None:
    if dj_mode not in DJ_MODES:
        raise ValueError(f"dj_mode must be one of {DJ_MODES}, got {dj_mode!r}")


def _check_lang(lang: str) -> None:
    if lang not in LANGS:
        raise ValueError(f"lang must be one of {LANGS}, got {lang!r}")


def _check_greek_mode(greek: str) -> None:
    if greek not in GREEK_MODES:
        raise ValueError(f"greek must be one of {GREEK_MODES}, got {greek!r}")


def _single_char_map(lang: str) -> dict[str, str]:
    return {k: v for k, v in TRANSLIT_DICT[lang]["tolatin"].items() if len(k) == 1}


@cache
def _auto_cyr_map() -> dict[str, str]:
    """Union of the mk/me/sr tables (they agree on shared letters) plus fallbacks; ISO 9 ǵ/ḱ as digraphs."""
    out = dict(_EXTRA_CYR)
    for lang in ("mk", "me", "sr"):
        out.update(_single_char_map(lang))
    out.update(_MK_CYR_DIGRAPHS)
    return out


@cache
def _lang_cyr_multi(lang: str) -> dict[str, str]:
    """Upper-case Cyrillic letters whose Latin form is a digraph, for the all-caps fix."""
    table = _single_char_map(lang)
    if lang == "mk":
        table.update(_MK_CYR_DIGRAPHS)
    return {k: v for k, v in table.items() if k.isupper() and len(v) > 1}


@cache
def _caps_re(chars: frozenset[str]) -> regex.Pattern[str]:
    cls = regex.escape("".join(sorted(chars)))
    return regex.compile(rf"[{cls}](?=\p{{Lu}})|(?<=\p{{Lu}})[{cls}](?!\p{{Ll}})")


def _caps_fix(text: str, multi: dict[str, str]) -> str:
    """Write digraphs in all-caps words fully upper-case: ЉУБОВ -> LJUBOV, ĐORĐE -> DJORDJE."""
    if not multi:
        return text
    return _caps_re(frozenset(multi)).sub(lambda m: multi[m.group()].upper(), text)


@cache
def _fold_map(dj_mode: str) -> dict[str, str]:
    out = _auto_cyr_map() | _BG_FOLD | _LATIN_SPECIAL | _DJ_FOLD[dj_mode]
    out["Ђ"], out["ђ"] = _DJ_FOLD[dj_mode]["Đ"], _DJ_FOLD[dj_mode]["đ"]
    return out


@cache
def _fold_table(dj_mode: str) -> tuple[dict[int, str], dict[str, str]]:
    fmap = _fold_map(dj_mode)
    multi = {k: v for k, v in fmap.items() if k.isupper() and len(v) > 1}
    return str.maketrans(fmap), multi


@cache
def _auto_table() -> tuple[dict[int, str], dict[str, str]]:
    amap = _auto_cyr_map()
    multi = {k: v for k, v in amap.items() if k.isupper() and len(v) > 1}
    return str.maketrans(amap), multi


def detect_script(text: str, *, dominance: float = 0.9) -> Script:
    """Return 'Cyrl'/'Latn'/'Grek' when that script holds >= `dominance` of the letters, else 'mixed'.

    'none' when the text has no Cyrillic, Latin or Greek letters. Use dominance=1.0 for a strict
    check. Letters of other scripts are ignored.
    """
    counts = {
        "Cyrl": len(_CYR_LETTER_RE.findall(text)),
        "Latn": len(_LAT_LETTER_RE.findall(text)),
        "Grek": len(_GRK_LETTER_RE.findall(text)),
    }
    total = sum(counts.values())
    if total == 0:
        return "none"
    for script in ("Cyrl", "Latn", "Grek"):
        if counts[script] / total >= dominance:
            return script  # type: ignore[return-value]
    return "mixed"


def to_latin(text: str, lang: Lang | None = "sr") -> str:
    """Transliterate Cyrillic and Greek to Latin, keeping Latin diacritics (Ћирић -> Ćirić).

    lang='sr' Gaj table, 'me' adds Ś/Ź, 'mk' ISO 9 then official digraphs (Ѓ->Gj, Ќ->Kj, Ѕ->Dz),
    'bg' the Streamlined System 2009 (Щерев -> Shterev, София -> Sofia). lang=None uses the union of
    the sr/me/mk tables (their letters never conflict), or the Bulgarian table when the text is
    recognisably Bulgarian (Ъ/Щ/Ѝ present, see is_bulgarian_cyrillic). Cyrillic letters missing from
    the chosen table (e.g. Ѐ in 'sr') fall back to the union. Greek is always ELOT 743
    (Παπαδόπουλος -> Papadopoulos) whatever the lang; 'el' and 'ro' use the auto rules for Cyrillic.
    lang='ro' also writes ș/ț in comma-below form (Ştefan -> Ștefan). Other Latin input passes
    through unchanged (NFC-normalised).
    """
    if lang is not None:
        _check_lang(lang)
    s = unicodedata.normalize("NFC", text)
    if lang == "ro":
        s = display_ro(s)
    if _GREEK_RE.search(s):
        s = greek_to_latin(s)
    if not _CYR_RE.search(s):
        return s
    if lang == "bg" or (lang not in CYRTRANSLIT_LANGS and is_bulgarian_cyrillic(s)):
        s = bg_to_latin(s)
    elif lang in CYRTRANSLIT_LANGS:
        s = cyrtranslit.to_latin(_caps_fix(s, _lang_cyr_multi(lang)), lang)
        if lang == "mk":
            s = s.translate(_MK_DIGRAPH_TABLE)
    if not _CYR_RE.search(s):
        return unicodedata.normalize("NFC", s)
    table, multi = _auto_table()
    return unicodedata.normalize("NFC", _caps_fix(s, multi).translate(table))


def fold_ascii(text: str, *, dj_mode: DjMode = "dj", greek: GreekMode = "keep") -> str:
    """Transliterate Cyrillic and fold diacritics to ASCII, preserving case and punctuation.

    č/ć->c, š->s, ž->z, đ->dj (or d with dj_mode='d'), ë->e, ç->c, ś->s, ź->z, ǵ->gj, ḱ->kj, ѕ->dz;
    Bulgarian ъ->a, щ->st; Romanian ă/â->a, î->i and every ș/ț encoding (comma-below, cedilla,
    decomposed, stray U+00B8) -> s/t; Hungarian á é í ó ö ő ú ü ű -> vowels. Invisible format
    characters (soft hyphen, zero-width space) are removed.

    Greek: greek='keep' (default; the lexicon match key) keeps Greek letters without accents or
    diaeresis, after repairing Latin homoglyphs inside Greek words ('KΔΑΠ' with Latin K -> 'ΚΔΑΠ').
    greek='elot' transliterates Greek with ELOT 743 first ('Παιδιά' -> 'Paidia'). Letters of other
    scripts (Arabic, ...) pass through without their diacritics.
    """
    _check_dj_mode(dj_mode)
    _check_greek_mode(greek)
    if text.isascii():
        return text
    table, multi = _fold_table(dj_mode)
    s = compose_stray_cedilla(unicodedata.normalize("NFC", text))
    if _GREEK_RE.search(s):
        s = greek_to_latin(s) if greek == "elot" else repair_homoglyphs(s)
    s = _caps_fix(s, multi).translate(table)
    s = _STRIP_RE.sub("", unicodedata.normalize("NFKD", s))
    return unicodedata.normalize("NFC", s)


def normalise_for_match(text: str, *, dj_mode: DjMode = "dj", greek: GreekMode = "keep") -> str:
    """Matching key: fold_ascii + lowercase (Greek final ς -> σ, i.e. casefold); intra-word
    hyphens/apostrophes dropped, other punctuation -> space, whitespace collapsed. Deterministic;
    same pipeline for text and lexicons ('ΕΚΔΗΛΏΣΕΙΣ' and 'εκδηλώσεις' -> 'εκδηλωσεισ').
    greek='elot' gives an all-ASCII key for Greek ('εκδηλώσεις' -> 'ekdiloseis').
    """
    s = fold_ascii(text, dj_mode=dj_mode, greek=greek).lower().replace("ς", "σ")
    s = _INTRA_RE.sub("", s)
    return _NONWORD_RE.sub(" ", s).strip()
