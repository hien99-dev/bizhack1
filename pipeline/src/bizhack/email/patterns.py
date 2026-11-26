"""Email local-part patterns: ASCII fold variants of names, domain pattern inference, candidates.

Variants fold each spelling axis (đ->dj|d; Macedonian ž->z|zh, š->s|sh, č->c|ch, ц->c|ts,
ѓ->gj|g, ќ->kj|k) consistently across first and last name, preferred spelling first. Bulgarian
names use the Streamlined 2009 spelling first, then normalise.bg_variants (Стойчев -> stoychev,
stoichev, stojchev; Христов -> hristov, khristov); Greek names use ELOT 743 first, then
normalise.greeklish_variants (Παπαδόπουλος -> papadopoulos, papadopulos); Romanian diacritics fold
to ASCII (Ștefănescu -> stefanescu) and hyphenated given names also appear hyphenated and dotted
(Ana-Maria -> anamaria, ana, ana-maria, ana.maria). Greek formal given names add their everyday
forms after the own-name spellings (Γεώργιος -> giorgos). Names are used in the person's own
(gendered) form: Цветковска is never turned into Cvetkovski and Παπαδοπούλου never into
Papadopoulos, except for matching published addresses (gender_forms=True).
"""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Iterable
from functools import cache, lru_cache
from typing import Literal

import regex

from bizhack.email.address import split_email, to_ascii_domain
from bizhack.email.institutional import SHARED_INSTITUTIONAL_DOMAINS
from bizhack.email.lexicons import GREEK_GIVEN_NAME_ALIASES, is_freemail_domain
from bizhack.normalise.bulgarian import bg_variants
from bizhack.normalise.greek import greeklish_variants, has_greek
from bizhack.normalise.names import greek_surname_forms, split_person_name
from bizhack.normalise.text import Lang, fold_ascii, normalise_for_match, to_latin

Pattern = Literal[
    "first.last", "firstlast", "f.last", "flast", "first", "last", "first_last", "last.first", "lastf",
    "first-last",
]  # fmt: skip

# Prior order (most common first) used to rank candidates when the domain pattern is unknown.
PATTERNS: tuple[Pattern, ...] = (
    "first.last", "firstlast", "f.last", "flast", "first", "last", "first_last", "last.first", "lastf",
    "first-last",
)  # fmt: skip

_TEMPLATES: dict[str, str] = {
    "first.last": "{f}.{l}", "firstlast": "{f}{l}", "f.last": "{fi}.{l}", "flast": "{fi}{l}",
    "first": "{f}", "last": "{l}", "first_last": "{f}_{l}", "last.first": "{l}.{f}", "lastf": "{l}{fi}",
    "first-last": "{f}-{l}",
}  # fmt: skip

# Domains whose addresses must never be guessed or learned from (CARNet AAI accounts, edu.mon.bg,
# sch.gr, RO ISJ county domains, gov-shared hosts; see S10 gating rules and email.institutional).
NO_DERIVE_SUFFIXES: tuple[str, ...] = tuple(SHARED_INSTITUTIONAL_DOMAINS)

# Spelling axes: letter -> (preferred, alternative). BCMS only varies đ; Macedonian varies all.
_AXES_ALL = {"đ": ("dj", "d")}
_AXES_MK = {"ž": ("z", "zh"), "š": ("s", "sh"), "č": ("c", "ch"), "c": ("c", "ts")}
_AXES_MK_DIGRAPHS = {"gj": ("gj", "g"), "kj": ("kj", "k")}
_MK_HINT_RE = regex.compile(r"[ЃЌЅѓќѕǴǵḰḱ]|(?:ски|ска|ско)\b", regex.IGNORECASE)
_PART_SPLIT_RE = regex.compile(r"[\s\-]+")
_NON_ALNUM_RE = regex.compile(r"[^a-z0-9]+")
_TRAILING_DIGITS_RE = regex.compile(r"\d+$")
_MAX_PAIRS = 32
_MATCH_MAX_PAIRS = 96  # linking/inference widen with aliases and gender forms
_VARIANT_LIMIT = 32  # per name, passed to bg_variants / greeklish_variants
_ALT_PENALTY = 5  # alias / other-gender spellings rank between the 1st and 2nd own spelling
# Bulgarian letters absent from Serbian/Macedonian Cyrillic, and letters that rule Bulgarian out.
_BG_LETTER_RE = regex.compile(r"[ЙйЯяЮюЬьЪъЩщЍѝ]")
_NOT_BG_RE = regex.compile(r"[ЂђЈјЉљЊњЋћЏџЃѓЌќЅѕЫыЭэЁёЄєЇїҐґ]")
_DIGIT_RE = regex.compile(r"\d")
_DIGITS_RE = regex.compile(r"\d+")
_HYPHEN_RE = regex.compile(r"\s*[-\u2010\u2011]+\s*")
# Structure sentinels that survive normalise_for_match: they carry the first/last split and the
# hyphen/space structure of each part through bg_variants / greeklish_variants.
_SEP_NAME, _SEP_HYPHEN, _SEP_SPACE = "0", "1", "2"

type _Segment = str | tuple[str, str, str]  # literal text, or (axis, preferred, alternative)


def _is_macedonian(text: str, lang: Lang | None) -> bool:
    return lang == "mk" or (lang is None and bool(_MK_HINT_RE.search(text)))


def _segments(latin: str, mk: bool) -> list[_Segment]:
    """Split lower-case Latin text into literal ASCII runs and spelling-axis choices."""
    s = latin.lower().replace("ǵ", "gj").replace("ḱ", "kj")
    out: list[_Segment] = []
    i = 0
    while i < len(s):
        two = s[i : i + 2]
        if mk and two in _AXES_MK_DIGRAPHS:
            out.append((two, *_AXES_MK_DIGRAPHS[two]))
            i += 2
            continue
        ch = s[i]
        if ch in _AXES_ALL:
            out.append((ch, *_AXES_ALL[ch]))
        elif mk and ch in _AXES_MK:
            out.append((ch, *_AXES_MK[ch]))
        else:
            out.append(fold_ascii(ch).lower())
        i += 1
    return out


def _render_segments(segs: list[_Segment], alt: frozenset[str]) -> str:
    return "".join(s if isinstance(s, str) else (s[2] if s[0] in alt else s[1]) for s in segs)


def _compound(text: str, *, surname: bool) -> list[str]:
    """Joined form first, then first part (and last part for surnames); hyphenated forms last.

    Hyphenated given names also get the hyphen and dot forms (Ana-Maria -> anamaria, ana,
    ana-maria, ana.maria); hyphenated surnames the hyphen form (horvatnovak, horvat, novak,
    horvat-novak).
    """
    parts = [p for p in (_NON_ALNUM_RE.sub("", t) for t in _PART_SPLIT_RE.split(text)) if p]
    if not parts:
        return []
    out = ["".join(parts)]
    if len(parts) > 1:
        out.append(parts[0])
        if surname:
            out.append(parts[-1])
            if "-" in text:
                out.append("-".join(parts))
        elif "-" in text:
            out.extend(["-".join(parts), ".".join(parts)])
    return list(dict.fromkeys(out))


type _Ranked = list[tuple[int, tuple[str, str]]]


def _compound_ranked(rank: int, first: str, last: str) -> _Ranked:
    firsts = _compound(first, surname=False) or [""]
    lasts = _compound(last, surname=True) or [""]
    return [
        (rank * 10 + i + j, (f, ln)) for i, f in enumerate(firsts) for j, ln in enumerate(lasts) if f or ln
    ]


def _variant_mode(text: str, lang: Lang | None) -> Literal["el", "bg"] | None:
    """'el' for Greek-script names, 'bg' for Bulgarian ones (lang='bg', or with lang=None Cyrillic
    using Й/Я/Ю/Ь/Ъ/Щ/Ѝ and none of the Serbian/Macedonian/Russian-only letters), else None."""
    if has_greek(text):
        return "el"
    if lang == "bg":
        return "bg"
    if lang is None and _BG_LETTER_RE.search(text) and not _NOT_BG_RE.search(text):
        return "bg"  # a superset of normalise.is_bulgarian_cyrillic (which needs Ъ/Щ/Ѝ)
    return None


def _encode(part: str) -> str:
    """'Ана-Мария Ива' -> 'Ана 1 Мария 2 Ива' (digits dropped; see the sentinels above)."""
    words = _HYPHEN_RE.sub("-", _DIGITS_RE.sub(" ", part)).split()
    pieces = [f" {_SEP_HYPHEN} ".join(p for p in w.split("-") if p) for w in words]
    return f" {_SEP_SPACE} ".join(p for p in pieces if p)


def _decode(tokens: list[str]) -> str:
    out: list[str] = []
    glue = ""
    for t in tokens:
        if t in (_SEP_HYPHEN, _SEP_SPACE):
            glue = "-" if t == _SEP_HYPHEN else " "
            continue
        if out:
            out.append(glue or " ")
        out.append(t)
        glue = ""
    return "".join(out)


def _script_pairs(first: str, last: str, mode: Literal["el", "bg"]) -> list[tuple[str, str]]:
    """(first, last) spellings from bg_variants / greeklish_variants over the whole name, so each
    spelling axis switches together for both parts. Variants with digits (Greeklish 8 for θ) are dropped."""
    variants = greeklish_variants if mode == "el" else bg_variants
    ef, el = _encode(first), _encode(last)
    text = f"{ef} {_SEP_NAME} {el}" if ef and el else ef or el
    if not text:
        return []
    out: list[tuple[str, str]] = []
    for v in variants(text, limit=_VARIANT_LIMIT):
        tokens = v.split()
        if any(_DIGIT_RE.search(t) for t in tokens if t not in (_SEP_NAME, _SEP_HYPHEN, _SEP_SPACE)):
            continue
        if ef and el:
            if _SEP_NAME not in tokens:
                continue
            i = tokens.index(_SEP_NAME)
            out.append((_decode(tokens[:i]), _decode(tokens[i + 1 :])))
        else:
            name = _decode(tokens)
            out.append((name, "") if ef else ("", name))
    return list(dict.fromkeys(out))


def _ranked_default(first: str, last: str, lang: Lang | None) -> _Ranked:
    mk = _is_macedonian(f"{first} {last}", lang)
    f_segs = _segments(to_latin(first, lang), mk)
    l_segs = _segments(to_latin(last, lang), mk)
    axes = sorted({s[0] for s in (*f_segs, *l_segs) if not isinstance(s, str)})
    choices = sorted(
        (frozenset(c) for n in range(len(axes) + 1) for c in itertools.combinations(axes, n)), key=len
    )
    ranked: _Ranked = []
    for rank, alt in enumerate(choices):
        ranked += _compound_ranked(rank, _render_segments(f_segs, alt), _render_segments(l_segs, alt))
    return ranked


def _ranked_own(first: str, last: str, lang: Lang | None) -> _Ranked:
    mode = _variant_mode(f"{first} {last}", lang)
    if mode is None:
        return _ranked_default(first, last, lang)
    ranked: _Ranked = []
    for rank, (f, ln) in enumerate(_script_pairs(first, last, mode)):
        ranked += _compound_ranked(rank, f, ln)
    return ranked


def _alias_keys(name: str) -> set[str]:
    keys = {normalise_for_match(name)}
    if has_greek(name):
        keys.add(normalise_for_match(to_latin(name, "el")))
    return keys - {""}


@cache
def _alias_index() -> dict[str, tuple[tuple[int, int], ...]]:
    index: dict[str, list[tuple[int, int]]] = {}
    for g, group in enumerate(GREEK_GIVEN_NAME_ALIASES):
        for pos, member in enumerate(group):
            for key in _alias_keys(member):
                index.setdefault(key, []).append((g, pos))
    return {k: tuple(v) for k, v in index.items()}


def given_name_aliases(given: str) -> list[str]:
    """Everyday forms of a Greek formal given name, or the formal name of an everyday one.

    'Γεώργιος' / 'ΓΕΩΡΓΙΟΣ' / 'Georgios' -> ['Γιώργος', 'Yiorgos', 'George']; 'Γιώργος' ->
    ['Γεώργιος']; 'Τάκης' -> ['Δημήτριος', 'Παναγιώτης']. Empty for names not in
    lexicons.GREEK_GIVEN_NAME_ALIASES.
    """
    own = _alias_keys(given.strip())
    out: dict[str, None] = {}
    for key in own:
        for g, pos in _alias_index().get(key, ()):
            group = GREEK_GIVEN_NAME_ALIASES[g]
            out.update(dict.fromkeys(group[1:] if pos == 0 else group[:1]))
    return [m for m in out if not _alias_keys(m) & own]


def _other_gender_surname(last: str) -> str | None:
    forms = greek_surname_forms(last)
    key = normalise_for_match(last)
    other = forms.female if key == normalise_for_match(forms.male) else forms.male
    return None if normalise_for_match(other) == key else other


@lru_cache(maxsize=8192)
def _name_pairs(
    first: str, last: str, lang: Lang | None, aliases: bool, gender_forms: bool, limit: int
) -> tuple[tuple[str, str], ...]:
    ranked = _ranked_own(first, last, lang)
    if lang == "el" or has_greek(f"{first} {last}"):
        alt_firsts = given_name_aliases(first) if aliases and first else []
        alt_lasts = [o for o in [_other_gender_surname(last)] if o] if gender_forms and last else []
        for f, ln in [*((a, last) for a in alt_firsts), *((first, o) for o in alt_lasts)]:
            ranked += [(s + _ALT_PENALTY, p) for s, p in _ranked_own(f, ln, lang)]
    ranked.sort(key=lambda x: x[0])
    return tuple(dict.fromkeys(pair for _, pair in ranked))[:limit]


def name_variants(
    first: str,
    last: str,
    lang: Lang | None = None,
    *,
    aliases: bool = True,
    gender_forms: bool = False,
) -> list[tuple[str, str]]:
    """Ranked (first, last) ASCII key pairs; either side may be '' when the name part is missing.

    Spelling axes are switched together for both names (Đorđe Đurić -> djordje/djuric, then
    dorde/duric; Борислав Стойчев -> borislav/stoychev, then borislav/stoichev ...), fewest
    alternative spellings first. lang='bg' (or recognisably Bulgarian Cyrillic) uses Streamlined
    2009 plus bg_variants, Greek script ELOT 743 plus greeklish_variants. For Greek names (Greek
    script or lang='el'), aliases=True adds the everyday/formal given name (Γεώργιος -> Γιώργος)
    and gender_forms=True the other gender's surname (Παπαδοπούλου -> Παπαδόπουλος), both ranked
    after the first own spelling. gender_forms is meant for matching published addresses only.
    """
    return list(_name_pairs(first, last, lang, aliases, gender_forms, _MAX_PAIRS))


def render(pattern: str, first: str, last: str) -> str | None:
    """Local part for a pattern; None when the pattern needs a missing name part."""
    tpl = _TEMPLATES[pattern]
    if ("{f" in tpl and not first) or ("{l}" in tpl and not last):
        return None
    return tpl.format(f=first, l=last, fi=first[:1])


def _ranked_locals(pairs: list[tuple[str, str]], pattern: str | None) -> list[str]:
    order = [p for p in PATTERNS if p != pattern]
    scored: list[tuple[tuple[int, int, int], str]] = []
    for v_rank, (f, ln) in enumerate(pairs):
        if pattern is not None and (local := render(pattern, f, ln)):
            scored.append(((0, v_rank, 0), local))
        for p_rank, p in enumerate(order):
            if local := render(p, f, ln):
                scored.append(((1, p_rank + v_rank, p_rank), local))
    scored.sort(key=lambda x: x[0])
    return list(dict.fromkeys(local for _, local in scored))


def local_part_variants(
    first: str,
    last: str,
    lang: Lang | None = None,
    *,
    aliases: bool = True,
    gender_forms: bool = False,
) -> list[str]:
    """All ranked local parts for a person over PATTERNS and fold variants ('djordje.djuric', ...)."""
    pairs = name_variants(first, last, lang, aliases=aliases, gender_forms=gender_forms)
    return _ranked_locals(pairs, None)


def detect_name_lang(text: str) -> Lang | None:
    """'el' for Greek-script names, 'bg' for recognisably Bulgarian Cyrillic (see name_variants),
    else None (the sr/me/mk union)."""
    return _variant_mode(text, None)


def match_pairs(first: str, last: str, lang: Lang | None = None) -> list[tuple[str, str]]:
    """Wide (first, last) key set for matching published addresses to people: name_variants with
    Greek aliases and both Greek surname genders, up to 96 pairs."""
    return list(_name_pairs(first, last, lang, True, True, _MATCH_MAX_PAIRS))


def infer_pattern(
    observed: Iterable[tuple[str, str]],
    *,
    domain: str | None = None,
    min_support: int = 1,
    lang: Lang | None = None,
) -> tuple[Pattern, int] | None:
    """Learn a domain's pattern from published (full_name, email) pairs.

    Returns (pattern, support_n) for the best-supported pattern (ties go to the more common
    pattern in PATTERNS order), or None below min_support. Pairs on other domains are ignored when
    `domain` is given; names without a surname cannot tell patterns apart and are skipped. Free-mail
    and shared institutional domains (skole.hr, edu.mon.bg, sch.gr, ISJ ...) never yield a pattern:
    their pairs are skipped and `domain=` such a domain returns None. Names are split with
    order='auto' and `lang` (default: detected per name, so Bulgarian patronymics are dropped) and
    matched with Greek aliases/gender forms (giorgos.papadopoulos for 'ΓΕΩΡΓΙΟΣ ΠΑΠΑΔΟΠΟΥΛΟΣ').
    """
    want = to_ascii_domain(domain) if domain else None
    if want is not None and not can_derive(want):
        return None
    support: Counter[Pattern] = Counter()
    for full_name, email in observed:
        try:
            local, dom = split_email(email)
        except ValueError:
            continue
        host = to_ascii_domain(dom)
        if host is None or (want is not None and host != want) or not can_derive(host):
            continue
        name_lang = lang or detect_name_lang(full_name)
        first, last = split_person_name(full_name, order="auto", lang=name_lang)
        if not first or not last:
            continue
        local = _TRAILING_DIGITS_RE.sub("", local.lower())
        pairs = match_pairs(first, last, name_lang)
        support.update({p for p in PATTERNS for f, ln in pairs if render(p, f, ln) == local})
    if not support:
        return None
    best = max(PATTERNS, key=lambda p: (support[p], -PATTERNS.index(p)))
    return (best, support[best]) if support[best] >= min_support else None


def can_derive(domain: str) -> bool:
    """False for free-mail and never-derive domains (shared institutional: skole.hr, edu.mon.bg,
    sch.gr and its school subdomains, RO ISJ county domains, *.syzefxis.gov.gr ...), where guessing
    is meaningless or barred and no domain pattern may be learned."""
    host = to_ascii_domain(domain)
    if host is None or is_freemail_domain(host):
        return False
    return not any(host == s or host.endswith("." + s) for s in NO_DERIVE_SUFFIXES)


def candidates(
    first: str,
    last: str,
    domain: str,
    pattern: str | None = None,
    max_n: int = 4,
    *,
    lang: Lang | None = None,
) -> list[str]:
    """Ranked candidate addresses on `domain`; the learned pattern's fold variants come first.

    Empty for free-mail and never-derive domains. The domain is returned in punycode.
    """
    if pattern is not None and pattern not in _TEMPLATES:
        raise ValueError(f"unknown pattern {pattern!r}; expected one of {PATTERNS}")
    host = to_ascii_domain(domain)
    if host is None or not can_derive(host):
        return []
    locals_ = _ranked_locals(name_variants(first, last, lang), pattern)
    return [f"{local}@{host}" for local in locals_[:max_n]]
