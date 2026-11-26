"""Name keys for people and organisations (stored as org/person columns, pg_trgm-indexed)."""

from __future__ import annotations

import unicodedata
from typing import Literal, NamedTuple, TypedDict

import regex

from .bulgarian import bg_variants, is_bulgarian_cyrillic
from .greek import greeklish_variants, has_greek
from .romanian import ro_ortho_key
from .text import Lang, normalise_for_match, to_latin

NameOrder = Literal["given_first", "surname_first", "auto"]

# Digraph-style ASCII (Macedonian ICAO/official style, also common informal BCMS usage).
# ć stays 'c' (the dominant ASCII spelling of -ić surnames); dž becomes 'dzh' via ž->zh.
_DIGRAPH = str.maketrans({"Ž": "Zh", "ž": "zh", "Č": "Ch", "č": "ch", "Š": "Sh", "š": "sh"})

# Academic/honorific tokens dropped by split_person_name (compared folded, without dots).
_TITLES = frozenset(
    {
        "dr", "prof", "doc", "mr", "mag", "dipl", "ing", "sc", "msc", "mba", "phd", "bsc", "univ", "spec",
        "prim", "akad", "gosp", "gdin", "gdja", "gda", "gospodin", "gospodja", "fra",
        # Romanian (prof. univ. dr., conf., lect., drd., arh., muzeograf, înv., d-na/dna, dl/d-l, ÎPS)
        "conf", "lect", "drd", "arh", "muzeograf", "inv", "diac", "dna", "dl", "ips",
        # Bulgarian (проф., доц., д-р, инж., г-жа/г-жо, г-н, госпожа, господин)
        "inz", "inzh", "gza", "gzo", "gn", "gospoza", "gospozha",
        # Greek (κ./κα/κος/κκ. = Mr/Mrs, Δρ., Καθ.)
        "κα", "κοσ", "κκ", "δρ", "καθ",
    }
)  # fmt: skip
# Tokens that are titles only when written with a dot (they are also names or words otherwise).
_DOTTED_TITLES = frozenset({"ec", "jr", "av", "pr", "ed", "gl", "as", "ps", "pc"})
# Tokens that are titles only right after another title ('prof. înv. primar', 'pr. paroh').
_FOLLOWER_TITLES = frozenset({"primar", "presc", "prescolar", "paroh", "univ"})
# Multi-dot abbreviations, compared with the dots removed ('ст.н.с.', 'mr.sc.').
_TITLE_COMPOUNDS = frozenset({"stns", "mrsc", "drsc", "glas"})
# Lower-case Greek 'κ.' is the honorific; capital 'Κ.' is usually an initial (Κωνσταντίνος).
_GREEK_KAPPA = "κ"
_GREEK_PATRONYMIC = frozenset({"του", "τησ"})
_PAREN_RE = regex.compile(r"\s*\([^()]*\)")
_SPACED_HYPHEN_RE = regex.compile(r"(?<=\p{Lu}[\p{L}\p{M}]*)\s+-\s+(?=\p{Lu})")


class NameKeys(TypedDict):
    name_latn: str
    key_ascii_dj: str
    key_ascii_d: str
    key_digraph: str


class GreekSurnameForms(NamedTuple):
    male: str  # nominative (Παπαδόπουλος)
    female: str  # genitive (Παπαδοπούλου)


def digraph_key(text: str) -> str:
    """Lower-case ASCII key with ž->zh, č->ch, š->sh, ǵ->gj, ḱ->kj, đ->dj (Živković -> zhivkovic)."""
    return normalise_for_match(to_latin(text, None).translate(_DIGRAPH))


def name_keys(name: str, lang: Lang | None = None) -> NameKeys:
    """Compute the stored name variants.

    name_latn keeps Latin diacritics (Ђорђевић -> Đorđević); key_ascii_dj / key_ascii_d fold đ to
    dj / d; key_digraph is the zh/ch/sh/gj/kj spelling. lang selects the table: None = union of
    sr/me/mk (safe because their letters do not conflict; Bulgarian text with Ъ/Щ and all Greek are
    detected), 'bg' = Streamlined 2009 (Борислав Стойчев -> Borislav Stoychev), 'el' = ELOT 743
    (Παπαδόπουλος -> Papadopoulos), 'ro' = comma-below display form (Ştefan -> Ștefan, key 'stefan').
    For bg/el every key is the romanised form (no đ, digraphs are already zh/ch/sh).
    """
    latn = " ".join(to_latin(name, lang).split())
    return NameKeys(
        name_latn=latn,
        key_ascii_dj=normalise_for_match(latn, dj_mode="dj"),
        key_ascii_d=normalise_for_match(latn, dj_mode="d"),
        key_digraph=digraph_key(latn),
    )


def name_variant_keys(name: str, lang: Lang | None = None, *, limit: int = 16) -> list[str]:
    """All ASCII match keys for a name, most canonical first (for person.name_keys / email matching).

    The name_keys values, the per-character fold of the original (normalise_for_match), then the
    language's informal spellings: Bulgarian legacy/informal variants (bg_variants), Greeklish
    (greeklish_variants) or the Romanian pre-1993 â/î key. Unique, at most `limit` entries.
    """
    keys = name_keys(name, lang)
    out: dict[str, None] = dict.fromkeys(
        [keys["key_ascii_dj"], keys["key_ascii_d"], keys["key_digraph"], normalise_for_match(name)]
    )
    if lang == "bg" or (lang is None and is_bulgarian_cyrillic(name)):
        out.update(dict.fromkeys(bg_variants(name, limit=limit)))
    if has_greek(name):
        out.update(dict.fromkeys(greeklish_variants(name, limit=limit)))
    if lang == "ro":
        out[ro_ortho_key(name)] = None
    return [k for k in out if k and k.isascii()][:limit]


# --- person names ---------------------------------------------------------------------------------


def _folded_parts(token: str) -> list[str]:
    return [p for p in normalise_for_match(token).replace(" ", ".").split(".") if p]


def _is_title(token: str, *, after_title: bool = False) -> bool:
    parts = _folded_parts(token)
    if not parts:
        return False
    dotted = "." in token
    if "".join(parts) in _TITLE_COMPOUNDS:
        return True
    if parts == [_GREEK_KAPPA]:
        return dotted and token[:1] == _GREEK_KAPPA  # 'κ.' honorific, 'Κ.' initial
    return all(
        p in _TITLES or (dotted and p in _DOTTED_TITLES) or (after_title and p in _FOLLOWER_TITLES)
        for p in parts
    )


def _is_suffix_segment(segment: str) -> bool:
    """', prof.' / ', dipl. oec.' style trailers: every token is a title or a 3+ char abbreviation."""
    tokens = segment.split()
    return bool(tokens) and all(_is_title(t) or (t.endswith(".") and len(t) > 2) for t in tokens)


def _drop_titles(tokens: list[str]) -> list[str]:
    kept: list[str] = []
    prev_title = False
    for t in tokens:
        prev_title = _is_title(t, after_title=prev_title)
        if not prev_title:
            kept.append(t)
    return kept or tokens


def _drop_patronymic_tou(tokens: list[str]) -> list[str]:
    """Greek 'ΓΕΩΡΓΙΟΣ ΤΟΥ ΙΩΑΝΝΗ' -> 'ΓΕΩΡΓΙΟΣ' (the father's name after 'του' is dropped)."""
    out: list[str] = []
    skip = False
    for i, t in enumerate(tokens):
        if skip:
            skip = False
            continue
        if i > 0 and normalise_for_match(t) in _GREEK_PATRONYMIC and i + 1 < len(tokens):
            skip = True
            continue
        out.append(t)
    return out


def _is_caps_word(token: str) -> bool:
    letters = [c for c in token if c.isalpha()]
    return len(letters) > 1 and all(c.isupper() for c in letters)


def _resolve_order(tokens: list[str], order: NameOrder, lang: Lang | None) -> NameOrder:
    if order != "auto":
        return order
    caps = [_is_caps_word(t) for t in tokens]
    if all(caps):  # register style: RO/GR/HU print 'SURNAME GIVEN', BG prints 'GIVEN [FATHER] SURNAME'
        return "surname_first" if lang in ("ro", "el") else "given_first"
    if sum(caps) == 1 and caps[0] and len(tokens) > 1:  # 'POPESCU Ion' (website style)
        return "surname_first"
    return "given_first"


def split_person_name(
    full: str, *, order: NameOrder = "given_first", lang: Lang | None = None
) -> tuple[str, str]:
    """Split a person's name into (first, last), keeping the original spelling.

    Deliberately simple: titles (dr., prof., mr. sc., prof. univ. dr., ing., ec., arh., pr.,
    muzeograf, проф., д-р, инж., κ., κα, Δρ., ...) and trailing title segments (', prof.') are
    dropped; parenthesised nicknames ('ΣΠΥΡΟΣ (ΣΑΚΗΣ)') and the Greek patronymic 'του Χ' are
    removed; 'ALEXANDRU - BOGDAN' is rejoined to 'ALEXANDRU-BOGDAN'. 'Horvat, Ivan' (one surname
    token, comma, 1-2 given names) is read as 'Last, First'; any other comma tail is treated as a
    role ('Ivan Horvat, ravnatelj').

    order='given_first' (default): the first token is the first name and the rest is the surname
    ('Ana Marija Horvat' -> ('Ana', 'Marija Horvat')). order='surname_first' reads register style
    'SURNAME GIVEN-NAMES' (RO ONRC/MF, Greek GEMI/Diavgeia): 'VIŞOESCU ALEXANDRU - BOGDAN' ->
    ('ALEXANDRU-BOGDAN', 'VIŞOESCU'). order='auto' uses surname_first for all-caps names when
    lang is 'ro'/'el', and treats a single all-caps token among mixed-case ones as the surname
    ('prof. POPESCU Ion' -> ('Ion', 'POPESCU')).

    lang='bg' drops the patronymic of 3-part Bulgarian names: 'Борислав Христов Стойчев' ->
    ('Борислав', 'Стойчев'), surname-first 'СТОЙЧЕВ БОРИСЛАВ ХРИСТОВ' -> ('БОРИСЛАВ', 'СТОЙЧЕВ').
    """
    text = _SPACED_HYPHEN_RE.sub("-", _PAREN_RE.sub("", " ".join(full.split())))
    segments = [s.strip() for s in text.split(",") if s.strip()]
    while len(segments) > 1 and _is_suffix_segment(segments[-1]):
        segments.pop()
    if not segments:
        return "", ""
    head = _drop_patronymic_tou(_drop_titles(segments[0].split()))
    if len(segments) > 1 and len(head) == 1:
        given = _drop_titles(segments[1].split())
        if 1 <= len(given) <= 2:
            return " ".join(given), head[0]
    resolved = _resolve_order(head, order, lang)
    if resolved == "surname_first" and len(head) > 1:
        surname, given = head[0], head[1:]
        if lang == "bg" and len(given) >= 2:
            given = given[:1]
        return " ".join(given), surname
    if lang == "bg" and len(head) >= 3:
        return head[0], head[-1]
    return head[0], " ".join(head[1:])


# --- Greek gendered surnames -----------------------------------------------------------------------

# (male suffix, female suffix), most specific first; Greek forms with and without accents.
_GR_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("όπουλος", "οπούλου"), ("οπουλος", "οπουλου"),
    ("ίδης", "ίδου"), ("άδης", "άδου"), ("ιδης", "ιδου"), ("αδης", "αδου"),
    ("ής", "ή"), ("ης", "η"), ("άς", "ά"), ("ας", "α"), ("ός", "ού"), ("ος", "ου"),
)  # fmt: skip
_LAT_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("opoulos", "opoulou"),
    ("idis", "idou"),
    ("adis", "adou"),
    ("is", "i"),
    ("as", "a"),
    ("os", "ou"),
)
# Female (genitive) endings that are only produced by the suffix rules above; any other -ου ending
# (Γεωργίου, Οικονόμου) is an invariant genitive surname, the same for men and women.
_GR_FEMALE_ONLY = ("οπούλου", "οπουλου", "ίδου", "άδου", "ιδου", "αδου")
_LAT_FEMALE_ONLY = ("opoulou", "idou", "adou")


def _strip_marks(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def _recase(template: str, word: str) -> str:
    if template.isupper():
        return word.upper()
    return word[:1].upper() + word[1:] if template[:1].isupper() else word


def _surname_part(part: str) -> GreekSurnameForms:
    if not part:
        return GreekSurnameForms(part, part)
    greek = has_greek(part)
    low = part.lower()
    if greek and part.isupper():  # all-caps Greek carries no accents
        low = unicodedata.normalize("NFC", _strip_marks(low))
    pairs = _GR_SUFFIXES if greek else _LAT_SUFFIXES
    female_only = _GR_FEMALE_ONLY if greek else _LAT_FEMALE_ONLY
    for male, female in pairs:
        if low.endswith(female) and (female in female_only or not female.endswith(("ου", "ού", "ou"))):
            return GreekSurnameForms(_recase(part, low[: -len(female)] + male), part)
    for male, female in pairs:
        if low.endswith(male):
            return GreekSurnameForms(part, _recase(part, low[: -len(male)] + female))
    return GreekSurnameForms(part, part)


def greek_surname_forms(surname: str) -> GreekSurnameForms:
    """Best-effort male nominative / female genitive pair of a Greek surname (Greek or Latin script).

    Παπαδόπουλος <-> Παπαδοπούλου (accent shift), Γεωργιάδης <-> Γεωργιάδου, Παπαδάκης <->
    Παπαδάκη, Παππάς <-> Παππά, Καραμανλής <-> Καραμανλή, ΠΑΠΑΔΟΠΟΥΛΟΣ <-> ΠΑΠΑΔΟΠΟΥΛΟΥ,
    Papadopoulos <-> Papadopoulou. Either form may be given. Invariant genitive surnames
    (Γεωργίου, Οικονόμου) and unknown endings return the same string twice; double-barrelled
    names are handled per part (Παπαδοπούλου-Νικολάου). Use the person's own form for email
    guesses; this only widens matching.
    """
    parts = surname.strip().split("-")
    forms = [_surname_part(p.strip()) for p in parts]
    return GreekSurnameForms("-".join(f.male for f in forms), "-".join(f.female for f in forms))
