"""Find email addresses in page text/HTML (incl. common obfuscations) and link them to people."""

from __future__ import annotations

import html
import unicodedata
from collections.abc import Iterable
from urllib.parse import unquote

import regex

from bizhack.email.address import is_valid_domain, split_email, to_ascii_domain
from bizhack.email.lexicons import local_tokens
from bizhack.email.patterns import detect_name_lang, match_pairs
from bizhack.normalise.names import split_person_name
from bizhack.normalise.text import Lang

# '@' words that never occur as prose between an address' local part and its domain: Bulgarian
# кльомба/клюмба/маймунка/маймунче, Greek παπάκι ('duckling'), Romanian arond ('a rond').
_STRONG_AT_WORDS = r"кльомба|клюмба|маймунка|маймунче|παπάκι|παπακι|arond"
_AT_WORDS = rf"at|et|@|ат|ет|majmun|majmunce|majmunče|{_STRONG_AT_WORDS}"
# Dot words used by the spaced '@x tačka y' repair (unchanged: no new prose risk there).
_SPACED_DOT_WORDS = r"dot|tocka|točka|tacka|tačka|pika|punkt|тачка|точка"
# Dot words for bracketed tokens and full 'ime at domena dot hr' shapes: + Greek τελεία, Romanian
# punct ('punct de lucru' is common prose, so these are never used by the spaced repair).
_DOT_WORDS = rf"{_SPACED_DOT_WORDS}|τελεία|τελεια|punct"
_OPEN, _CLOSE = r"[\[\(\{<]", r"[\]\)\}>]"

_CF_ATTR_RE = regex.compile(r"""data-cfemail\s*=\s*["']?([0-9a-fA-F]{4,})""")
_CF_LINK_RE = regex.compile(r"/cdn-cgi/l/email-protection#([0-9a-fA-F]{4,})")
_CF_PLACEHOLDER_RE = regex.compile(r"\[\s*email\s+protected\s*\]", regex.IGNORECASE)
_JS_ESCAPE_RE = regex.compile(r"\\u00([0-9a-fA-F]{2})")
_INVISIBLE_RE = regex.compile(r"[\u00ad\u200b-\u200d\u2060\ufeff]")  # soft hyphen, zero-width chars, BOM
_MAILTO_RE = regex.compile(r"mailto:\s*([^\s\"'<>]+)", regex.IGNORECASE)
# Real HTML tags/comments only: '<ivana@x.hr>' (no tag-name boundary) and '<at>'/'<dot>' are kept.
_TAG_RE = regex.compile(
    r"<!--.*?-->|<(?!(?:at|et|dot|arond|punct)\s*>)/?[A-Za-z][A-Za-z0-9:-]*(?:\s[^<>]*)?/?>", regex.DOTALL
)
_AT_BRACKET_RE = regex.compile(rf"\s*{_OPEN}\s*(?:{_AT_WORDS})\s*{_CLOSE}\s*", regex.IGNORECASE)
_DOT_BRACKET_RE = regex.compile(rf"\s*{_OPEN}\s*(?:{_DOT_WORDS}|\.)\s*{_CLOSE}\s*", regex.IGNORECASE)
_LBL = r"[\p{L}\p{N}-]+"
# Bare words only in the full 'ime at domena dot hr' shape, so prose 'at' is never rewritten.
_BARE_RE = regex.compile(
    rf"(?<![\w.@])([A-Za-z0-9._%+-]+)\s+(?:at|et|{_STRONG_AT_WORDS})\s+"
    rf"((?:{_LBL}\s+(?:{_DOT_WORDS})\s+)+\p{{L}}{{2,}})\b",
    regex.IGNORECASE,
)
# Strong '@' words may also sit before a domain with real dots: 'info παπάκι gmail.com',
# 'office кльомба abv . bg', 'contact arond scoala.ro'.
_BARE_STRONG_RE = regex.compile(
    rf"(?<![\w.@])([A-Za-z0-9._%+-]+)\s+(?:{_STRONG_AT_WORDS})\s+"
    rf"({_LBL}(?:(?:[ \t]*\.[ \t]*|\s+(?:{_DOT_WORDS})\s+){_LBL})+)",
    regex.IGNORECASE,
)
_BARE_DOT_RE = regex.compile(rf"\s+(?:{_DOT_WORDS})\s+", regex.IGNORECASE)
_SPACED_REAL_DOT_RE = regex.compile(r"[ \t]*\.[ \t]*")
# Cheap pre-checks so the costlier substitutions only run on text that can contain them.
_AT_HINT_RE = regex.compile(rf"{_OPEN}\s*(?:{_AT_WORDS})\s*{_CLOSE}", regex.IGNORECASE)
_DOT_HINT_RE = regex.compile(rf"{_OPEN}\s*(?:{_DOT_WORDS}|\.)\s*{_CLOSE}", regex.IGNORECASE)
_BARE_HINT_RE = regex.compile(
    rf"\s(?:at|et|{_STRONG_AT_WORDS})\s[^\n]{{0,120}}?\s(?:{_DOT_WORDS})\s", regex.IGNORECASE
)
_STRONG_HINT_RE = regex.compile(rf"\s(?:{_STRONG_AT_WORDS})\s", regex.IGNORECASE)
_SPACED_AT_RE = regex.compile(r"(?<=[A-Za-z0-9._%+-])[ \t]*@[ \t]+(?=[\p{L}\p{N}])")
_SPACED_DOT_RE = regex.compile(
    rf"(@[\p{{L}}\p{{N}}-]+(?:\.[\p{{L}}\p{{N}}-]+)*)(?:[ \t]+\.[ \t]*|[ \t]+(?:{_SPACED_DOT_WORDS})[ \t]+)"
    rf"(?=[\p{{L}}\p{{N}}])",
    regex.IGNORECASE,
)
_LABEL = r"[\p{L}\p{N}](?:[\p{L}\p{N}-]*[\p{L}\p{N}])?"
_EMAIL_RE = regex.compile(rf"([A-Za-z0-9._%+-]+)@({_LABEL}(?:\.{_LABEL})+)")
_GLUED_DIGITS_RE = regex.compile(r"^\d{6,}(?=[a-z])")
_CASE_BREAK_RE = regex.compile(r"^([a-z]+)(?=[A-Z])")
_ASCII_PREFIX_RE = regex.compile(r"^([A-Za-z]{2,})(?=[^\x00-\x7f])")
_HEX32_RE = regex.compile(r"^[0-9a-f]{32}$")

# File extensions that show up as fake TLDs (logo@2x.png) and junk/placeholder domains.
_FILE_EXTS = frozenset(
    {"png", "jpg", "jpeg", "gif", "svg", "webp", "bmp", "ico", "tif", "tiff", "avif", "heic", "css", "js",
     "json", "pdf", "mp4", "webm", "woff", "woff2", "ttf", "eot", "php", "html", "htm"}
)  # fmt: skip
_JUNK_DOMAINS = frozenset(
    {"example.com", "example.org", "example.net", "domain.com", "yourdomain.com", "sentry.io",
     "wixpress.com", "sentry-next.wixpress.com"}
)  # fmt: skip


def decode_cfemail(hex_str: str) -> str | None:
    """Decode a Cloudflare email-protection token (first byte is the XOR key)."""
    try:
        data = bytes.fromhex(hex_str)
    except ValueError:
        return None
    if len(data) < 2:
        return None
    key = data[0]
    try:
        return bytes(b ^ key for b in data[1:]).decode("utf-8")
    except UnicodeDecodeError:
        return None


def _cf_sub(m: regex.Match[str]) -> str:
    decoded = decode_cfemail(m.group(1))
    return f" {decoded} " if decoded else " "


def _mailto_target(raw: str) -> str:
    return unquote(raw).split("?", 1)[0].replace(",", " ").replace(";", " ")


def _tag_sub(m: regex.Match[str]) -> str:
    """Replace a tag with a space, keeping addresses hidden in its mailto:/Cloudflare attributes."""
    tag = m.group()
    found = [decode_cfemail(h) for h in (*_CF_ATTR_RE.findall(tag), *_CF_LINK_RE.findall(tag))]
    found += [_mailto_target(t) for t in _MAILTO_RE.findall(tag)]
    return " " + " ".join(f for f in found if f) + " "


def _join_domain(spaced: str) -> str:
    """'abv τελεία bg' / 'abv . bg' -> 'abv.bg'."""
    return _SPACED_REAL_DOT_RE.sub(".", _BARE_DOT_RE.sub(".", spaced))


def _deobfuscate(text: str) -> str:
    s = _TAG_RE.sub(_tag_sub, text) if "<" in text else text
    s = _CF_LINK_RE.sub(_cf_sub, s)
    s = _MAILTO_RE.sub(lambda m: f" {_mailto_target(m.group(1))} ", s)
    for _ in range(2):  # double-escaped '&amp;#64;'
        if "&" not in s:
            break
        s = html.unescape(s)
    s = _JS_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), s)
    s = _CF_PLACEHOLDER_RE.sub(" ", s)
    s = _INVISIBLE_RE.sub("", unicodedata.normalize("NFKC", s))
    if _AT_HINT_RE.search(s):
        s = _AT_BRACKET_RE.sub("@", s)
    if _DOT_HINT_RE.search(s):
        s = _DOT_BRACKET_RE.sub(".", s)
    if _BARE_HINT_RE.search(s):
        s = _BARE_RE.sub(lambda m: f"{m.group(1)}@{_BARE_DOT_RE.sub('.', m.group(2))}", s)
    if _STRONG_HINT_RE.search(s):
        s = _BARE_STRONG_RE.sub(lambda m: f"{m.group(1)}@{_join_domain(m.group(2))}", s)
    s = _SPACED_AT_RE.sub("@", s)
    prev = None
    while prev != s:
        prev, s = s, _SPACED_DOT_RE.sub(r"\1.", s)
    return s


def _clean_local(local: str) -> str | None:
    local = _GLUED_DIGITS_RE.sub("", local.lower()).strip(".-_+%")
    if not local or len(local) > 64 or ".." in local:
        return None
    return local


def _trim_tail(label: str) -> str:
    """Cut text glued onto the TLD: 'hrTel' -> 'hr', 'hrТелефон' -> 'hr', 'hr091' -> 'hr'."""
    if m := _CASE_BREAK_RE.match(label) or _ASCII_PREFIX_RE.match(label):
        label = m.group(1)
    return label if label.lower().startswith("xn--") else label.rstrip("0123456789")


def _clean_domain(domain: str) -> str | None:
    labels = domain.split(".")
    labels[-1] = _trim_tail(labels[-1])
    while len(labels) >= 2:
        if labels[-1].lower() in _FILE_EXTS:
            return None
        host = to_ascii_domain(".".join(labels))
        if host and is_valid_domain(host):
            if host in _JUNK_DOMAINS or any(host.endswith("." + j) for j in _JUNK_DOMAINS):
                return None
            return host
        labels.pop()  # sentence glued on: 'muzej.hr.Radno' -> 'muzej.hr'
    return None


def normalise_email(raw: str) -> str | None:
    """Canonical lower-case address with a punycode domain, or None when it is not a usable address."""
    try:
        local, domain = split_email(raw)
    except ValueError:
        return None
    clean_local = _clean_local(local)
    host = _clean_domain(domain)
    if clean_local is None or host is None or _HEX32_RE.match(clean_local):
        return None
    return f"{clean_local}@{host}"


def extract_emails(text: str) -> list[str]:
    """All addresses in text/HTML, lower-cased, punycode domains, deduped in order of appearance.

    Handles HTML tags (incl. info<span>@</span>x.hr), mailto: links (percent-encoded, ?subject=),
    HTML/JS entities (&#64;, \\u0040), Cloudflare email protection, '[at]'/'(at)'/'{et}'/'[@]'
    and '[dot]'/'(točka)' tokens, 'ime at domena dot hr', spaced 'ime @ domena . me', zero-width
    characters and trailing punctuation. Rejects image names (logo@2x.png), unknown TLDs and
    placeholder domains.

    BG/GR/RO words: '@' as кльомба/клюмба/маймунка/маймунче (BG), παπάκι (GR), arond (RO) and
    at/ат; '.' as точка (BG), τελεία (GR), punct (RO). They work in brackets ('[παπάκι]',
    '(punct)'), in the full bare shape ('info παπάκι gmail τελεία com', 'ion arond yahoo punct
    com') and, for the unambiguous '@' words, before a real-dot domain ('office кльомба abv.bg').
    """
    if not text:
        return []
    out: dict[str, None] = {}
    seen: set[str] = set()
    for m in _EMAIL_RE.finditer(_deobfuscate(text)):
        raw = m.group(0)
        if raw in seen:  # footers repeat the same address on every page block
            continue
        seen.add(raw)
        if email := normalise_email(raw):
            out.setdefault(email, None)
    return list(out)


def _is_all_caps(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) > 1 and all(c.isupper() for c in letters)


def _name_score(tokens: list[str], joined: str, person: str, lang: Lang | None) -> int:
    """3 = first and last name, 2 = surname, 1 = first name only, 0 = no match.

    All-caps register names are ambiguous between 'SURNAME GIVEN' (RO/GR) and 'GIVEN SURNAME' (BG),
    so a full-name match in the other order also scores 3 ('ipopescu' for 'POPESCU ION').
    """
    name_lang = lang or detect_name_lang(person)
    first, last = split_person_name(person, order="auto", lang=name_lang)
    score = _pair_score(tokens, joined, first, last, name_lang)
    if score < 3 and _is_all_caps(person):
        given_first = split_person_name(person, order="given_first", lang=name_lang)
        swapped = (
            split_person_name(person, order="surname_first", lang=name_lang)
            if (first, last) == given_first
            else given_first
        )
        if swapped != (first, last) and _pair_score(tokens, joined, *swapped, name_lang) == 3:
            return 3
    return score


def _pair_score(tokens: list[str], joined: str, first: str, last: str, lang: Lang | None) -> int:
    pairs = match_pairs(first, last, lang)
    firsts = {f for f, _ in pairs if len(f) >= 2}
    lasts = {lv for _, lv in pairs if len(lv) >= 2}
    token_set = set(tokens)
    for f in firsts:
        for lv in lasts:
            if (f in token_set and lv in token_set) or joined in {f + lv, lv + f, f[0] + lv, lv + f[0]}:
                return 3
    if any(lv in token_set and len(lv) >= 3 for lv in lasts):
        return 2
    if any(f in token_set and len(f) >= 3 for f in firsts):
        return 1
    return 0


def link_email_to_names(email: str, people: Iterable[str], *, lang: Lang | None = None) -> str | None:
    """The person whose folded name keys (đ->dj|d, MK variants) appear in the local part, else None.

    Full name beats surname beats first name; a tie between people returns None. Bulgarian
    (Streamlined + legacy spellings, patronymic dropped) and Greek names (ELOT + Greeklish, everyday
    given-name aliases, both surname genders) are matched too; `lang` overrides the per-name
    detection (pass 'bg' for Bulgarian names without Ъ/Щ/Й/Я/Ю/Ь, 'ro'/'el' for register-style
    'SURNAME Given' names).
    """
    try:
        local, _ = split_email(email)
    except ValueError:
        return None
    tokens = local_tokens(local)
    if not tokens:
        return None
    joined = "".join(tokens)
    scored = sorted(((_name_score(tokens, joined, p, lang), p) for p in people if p.strip()), reverse=True)
    if not scored or scored[0][0] == 0:
        return None
    if len(scored) > 1 and scored[1][0] == scored[0][0] and scored[1][1] != scored[0][1]:
        return None
    return scored[0][1]
