"""Bulgarian: Streamlined System romanisation (ДВ 19/2009, UN 2012), variants and chat-Latin folds.

No library implements the 2009 law (cyrtranslit 'bg' gives Ъ->Ă, Ь->J and lacks the -ия rule;
Unidecode gives Щ->Shch, Х->Kh), so the 30-letter table is written out here. Rules: а a ... ж zh,
ц ts, ч ch, ш sh, щ sht, ъ a, ь y, ю yu, я ya; word-final -ия -> -ia (София -> Sofia); the
statutory exception България -> Bulgaria. Digraphs are case-aware (Цветан -> Tsvetan, ЦВЕТАН ->
TSVETAN), unlike cyrtranslit's 'TSvetan'.
"""

from __future__ import annotations

import itertools
import unicodedata

import regex

_STREAMLINED_LOWER: dict[str, str] = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y", "ю": "yu",
    "я": "ya", "ѝ": "i",
}  # fmt: skip
STREAMLINED: dict[str, str] = {
    **_STREAMLINED_LOWER,
    **{k.upper(): (v[:1].upper() + v[1:]) for k, v in _STREAMLINED_LOWER.items()},
}
_MULTI_UPPER = {k: v.upper() for k, v in STREAMLINED.items() if k.isupper() and len(v) > 1}
_TABLE = str.maketrans(STREAMLINED)

# Letters that mark Bulgarian (absent from Serbian/Macedonian Cyrillic) and letters that rule it out.
_BG_MARKERS_RE = regex.compile(r"[ЪъЩщЍѝ]")
_NOT_BG_RE = regex.compile(r"[ЂђЈјЉљЊњЋћЏџЃѓЌќЅѕЫыЭэЁёЄєЇїҐґ]")
_CYR_RE = regex.compile(r"\p{Script=Cyrillic}")

_FINAL_IA_RE = regex.compile(r"(?<=\p{L})([иИ])([яЯ])(?![\p{L}\p{M}])")
_BULGARIA_RE = regex.compile(r"(?<![\p{L}\p{M}])България(?![\p{L}\p{M}])", flags=regex.IGNORECASE)
_CAPS_RE = regex.compile(
    "["
    + regex.escape("".join(_MULTI_UPPER))
    + r"](?=\p{Lu})|(?<=\p{Lu})["
    + regex.escape("".join(_MULTI_UPPER))
    + r"](?!\p{Ll})"
)


def is_bulgarian_cyrillic(text: str) -> bool:
    """True when the Cyrillic in text is recognisably Bulgarian: it has Ъ, Щ or Ѝ and none of the
    letters Bulgarian lacks (Ђ Ј Љ Њ Ћ Џ Ѓ Ќ Ѕ of Serbian/Macedonian, Ы Э Ё Є Ї Ґ of Russian/Ukrainian).

    Short BG strings without Ъ/Щ ('Мария Иванова') are not detectable: pass lang='bg' for those.
    """
    return bool(_BG_MARKERS_RE.search(text)) and not _NOT_BG_RE.search(text)


def _bulgaria(m: regex.Match[str]) -> str:
    word = m.group()
    if word.isupper():
        return "BULGARIA"
    return "Bulgaria" if word[:1].isupper() else "bulgaria"


def _final_ia(m: regex.Match[str]) -> str:
    i, ya = m.group(1), m.group(2)
    return ("I" if i.isupper() else "i") + ("A" if ya.isupper() else "a")


def bg_to_latin(text: str) -> str:
    """Streamlined System 2009: 'Борислав Стойчев' -> 'Borislav Stoychev', 'Щерев' -> 'Shterev',
    'ЦВЕТАН' -> 'TSVETAN', 'София' -> 'Sofia', 'Мария' -> 'Maria', 'България' -> 'Bulgaria',
    'Кольо' -> 'Kolyo'. Non-Bulgarian letters and other scripts are left as they are (NFC)."""
    s = unicodedata.normalize("NFC", text)
    if not _CYR_RE.search(s):
        return s
    s = _BULGARIA_RE.sub(_bulgaria, s)
    s = _FINAL_IA_RE.sub(_final_ia, s)
    s = _CAPS_RE.sub(lambda m: _MULTI_UPPER[m.group()], s)
    return unicodedata.normalize("NFC", s.translate(_TABLE))


# --- variants ----------------------------------------------------------------------------------------

# Spelling axes (Streamlined first). Every occurrence of a letter follows the same choice.
_AXES: dict[str, tuple[str, ...]] = {
    "ж": ("zh", "j", "z"),
    "ц": ("ts", "c", "tz", "cz"),
    "ч": ("ch", "c"),
    "ш": ("sh", "s"),
    "щ": ("sht", "st", "sch", "shh", "ct"),
    "ъ": ("a", "u", "y", ""),
    "х": ("h", "kh"),
    "й": ("y", "i", "j"),
    "ю": ("yu", "iu", "ju"),
    "я": ("ya", "ia", "ja", "q"),
    "дж": ("dzh", "dj", "j"),
    "ьо": ("yo", "io"),
    "ия#": ("ia", "iya", "ija", "iq"),  # word-final -ия
}
_UNIT_RE = regex.compile(r"дж|ьо|ия(?![\p{L}\p{M}])|.", flags=regex.DOTALL)


def _segments(text: str) -> list[str | tuple[str, tuple[str, ...]]]:
    s = _BULGARIA_RE.sub(_bulgaria, unicodedata.normalize("NFC", text)).lower()
    out: list[str | tuple[str, tuple[str, ...]]] = []
    for m in _UNIT_RE.finditer(s):
        unit = m.group()
        if unit == "ия" and m.start() > 0 and s[m.start() - 1].isalpha():
            out.append(("ия#", _AXES["ия#"]))
        elif unit == "ия":
            out.extend([STREAMLINED["и"], ("я", _AXES["я"])])
        elif unit in _AXES:
            out.append((unit, _AXES[unit]))
        else:
            out.append(STREAMLINED.get(unit, unit))
    return out


def bg_variants(text: str, *, limit: int = 32) -> list[str]:
    """Lower-case Latin spellings of Bulgarian text: Streamlined 2009 first, then legacy/informal.

    Axes, each switched consistently over the whole text: ж zh|j|z; ц ts|c|tz|cz; ч ch|c;
    ш sh|s; щ sht|st|sch|shh|ct; ъ a|u|y|''; х h|kh; й y|i|j; ю yu|iu|ju; я ya|ia|ja|q;
    дж dzh|dj|j; ьо yo|io; word-final ия ia|iya|ija|iq. Fewest switched axes first:
    'Надежда' -> ['nadezhda', 'nadejda', 'nadezda', ...]. Keys are normalise_for_match-style.
    """
    from .text import normalise_for_match  # local import: text imports this module

    segs = _segments(text)
    axes = list(dict.fromkeys(s[0] for s in segs if isinstance(s, tuple)))
    sizes = {a: len(_AXES[a]) for a in axes}

    def render(pick: dict[str, int]) -> str:
        return "".join(s if isinstance(s, str) else s[1][pick.get(s[0], 0)] for s in segs)

    out: dict[str, None] = {}
    budget = 8 * limit + 64
    for size in range(len(axes) + 1):
        for combo in itertools.combinations(axes, size):
            for picks in itertools.product(*(range(1, sizes[a]) for a in combo)):
                key = normalise_for_match(render(dict(zip(combo, picks, strict=True))))
                if key:
                    out.setdefault(key)
                budget -= 1
                if len(out) >= limit or budget <= 0:
                    return list(out)
    return list(out)


# 'шльокавица' chat-Latin: digits and letters standing in for Cyrillic glyphs.
_SHLIOK_RE = regex.compile(r"(?<=[a-z])6t|6t(?=[a-z])|(?<=[a-z])[46]|[46](?=[a-z])|[qwx]")
_SHLIOK_MAP = {"4": "ch", "6": "sh", "6t": "sht", "q": "ya", "w": "v"}


def fold_shliokavitsa(text: str) -> list[str]:
    """Fold Bulgarian chat-Latin to Streamlined-style keys: 4->ch, 6->sh, 6t->sht, q->ya, w->v and
    x->zh or h (both readings returned, 'zh' first). Digits are only folded inside words, so '4 деца'
    or '2026' are untouched: '4italishte' -> ['chitalishte'], 'xubava' -> ['zhubava', 'hubava'].
    """
    from .text import normalise_for_match

    s = normalise_for_match(text)
    out: list[str] = []
    for x in ("zh", "h"):

        def sub(m: regex.Match[str], x: str = x) -> str:
            return x if m.group() == "x" else _SHLIOK_MAP[m.group()]

        out.append(_SHLIOK_RE.sub(sub, s))
    return list(dict.fromkeys(out))
