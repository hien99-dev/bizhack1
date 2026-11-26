"""S9 people extraction, pure parts: source selection, prompt bundle and post-processing.

Only text near a decision-maker title (or an email) is sent: lines that hit a persona title of the
country (excluded titles such as 'animator' do not count) plus two lines of context, from team /
contact / about / home pages and social bios, best pages first. No such line -> no LLM call.
After the call every name must occur in its source (fuzzy, Cyrillic/Latin folded), roles are
mapped to persona + tier with PersonaPack.match_title only when the role text is in the source,
emails must be printed in the source, and people are deduplicated on their name keys.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import cache

import regex

from bizhack.email import extract_emails, normalise_email
from bizhack.lexicon import PersonaPack, default_lexicon_dir, load_personas, match_key, verify_quote
from bizhack.lexicon.index import TermIndex
from bizhack.lexicon.model import term_keys
from bizhack.normalise import name_variant_keys, normalise_for_match, to_latin
from bizhack.normalise.text import Lang
from bizhack.qualify.bundle import Source

from .schema import PeopleOut

MAX_CHARS_PER_SOURCE = 3_000
MAX_BUNDLE_CHARS = 9_000
CONTEXT_LINES = 2
NAME_MATCH_THRESHOLD = 85
_KIND_ORDER = {"team": 0, "contact": 1, "about": 2, "ig": 3, "home": 4, "events": 5, "other": 6}
_TIER_ORDER = {"T1": 0, "T2": 1, "T3": 2}
_NAME_TOKEN_RE = regex.compile(r"^[\p{L}][\p{L}\p{M}'’.-]*$")
_EMAIL_HINT_RE = regex.compile(r"@|\[\s*at\s*\]|\(\s*at\s*\)", regex.I)


@dataclass(frozen=True)
class PersonCandidate:
    full_name: str
    name_latn: str
    name_key: str
    name_keys: tuple[str, ...]
    source_url: str
    source_type: str  # org_site | org_social
    role_raw: str | None = None
    role_norm: str | None = None
    persona_key: str | None = None
    role_tier: str | None = None
    email: str | None = None
    quote: str | None = None

    @property
    def rank(self) -> tuple[int, int]:
        return (_TIER_ORDER.get(self.role_tier or "", 3), 0 if self.email else 1)


@cache
def default_personas() -> PersonaPack:
    return load_personas(default_lexicon_dir() / "personas.yaml")


_TITLE_INDEXES: dict[tuple[int, str], tuple[PersonaPack, TermIndex[str]]] = {}


def _title_index(pack: PersonaPack, country: str) -> TermIndex[str]:
    key = (id(pack), country.upper())
    hit = _TITLE_INDEXES.get(key)
    if hit is None or hit[0] is not pack:
        cp = pack.countries[country.upper()]
        index = TermIndex(
            (k, pk, False) for pk, p in cp.personas.items() for t in p.titles for k in term_keys(t)
        )
        hit = _TITLE_INDEXES[key] = (pack, index)
    return hit[1]


def mentions_title(pack: PersonaPack, country: str, text: str) -> bool:
    """True when `text` contains a (non-excluded) persona title of the country."""
    if country.upper() not in pack.countries:
        return False
    return bool(_title_index(pack, country).scan(match_key(text)))


def select_lines(text: str, pack: PersonaPack, country: str, *, max_chars: int = MAX_CHARS_PER_SOURCE) -> str:
    """Lines with a title or an email, plus CONTEXT_LINES of context each side, in page order."""
    lines = [ln.strip() for ln in text.splitlines()]
    keep: set[int] = set()
    for i, line in enumerate(lines):
        if line and (mentions_title(pack, country, line) or _EMAIL_HINT_RE.search(line)):
            keep.update(range(max(0, i - CONTEXT_LINES), min(len(lines), i + CONTEXT_LINES + 1)))
    out: list[str] = []
    used = 0
    prev = -2
    for i in sorted(keep):
        if not lines[i]:
            continue
        if prev >= 0 and any(lines[j] for j in range(prev + 1, i)):
            out.append("[...]")
        if used + len(lines[i]) > max_chars:
            break
        out.append(lines[i])
        used += len(lines[i]) + 1
        prev = i
    return "\n".join(out).strip()


def people_sections(
    sources: Sequence[Source], pack: PersonaPack, country: str, *, max_chars: int = MAX_BUNDLE_CHARS
) -> list[tuple[Source, str]]:
    """(source, selected text) for sources that mention a title, best kinds first, within budget."""
    if not any(mentions_title(pack, country, s.text) for s in sources if s.text):
        return []
    picked: list[tuple[Source, str]] = []
    budget = max_chars
    for src in sorted(sources, key=lambda s: _KIND_ORDER.get(s.kind, 6)):
        if src.channel == "event" or not src.text or budget < 200:
            continue
        body = select_lines(src.text, pack, country, max_chars=min(MAX_CHARS_PER_SOURCE, budget))
        if body and mentions_title(pack, country, body):
            picked.append((src, body))
            budget -= len(body)
    return picked


def render_bundle(sections: Sequence[tuple[Source, str]]) -> str:
    return "\n\n".join(
        f"=== SOURCE {i}: {src.url} ({src.channel}, {src.kind}) ===\n{body}"
        for i, (src, body) in enumerate(sections, start=1)
    )


def _clean_name(raw: str) -> str | None:
    name = " ".join((raw or "").replace(" ", " ").split()).strip(" ,;:-–")
    tokens = name.split()
    if not 2 <= len(tokens) <= 5 or len(name) > 80:
        return None
    if not all(_NAME_TOKEN_RE.match(t) for t in tokens):
        return None
    if sum(1 for t in tokens if len(t.rstrip(".")) >= 2) < 2:  # 'M. J.' is not a name
        return None
    return name


def _ordered_sources(url: str, sources: Sequence[Source]) -> list[Source]:
    first = [s for s in sources if s.url == url]
    return first + [s for s in sources if s not in first]


def _verified_in(value: str, sources: Sequence[Source], threshold: float) -> Source | None:
    for src in sources:
        ok, _ = verify_quote(value, src.text, threshold, min_fuzzy_len=8)
        if ok:
            return src
    return None


def postprocess(
    out: PeopleOut,
    sources: Sequence[Source],
    *,
    country: str,
    pack: PersonaPack,
    org_name: str | None = None,
    lang: Lang | None = None,
) -> list[PersonCandidate]:
    """Verified, persona-mapped, deduplicated people (best tier first)."""
    org_key = match_key(org_name or "")
    people: list[PersonCandidate] = []
    for p in out.people:
        name = _clean_name(p.full_name)
        if name is None:
            continue
        key = normalise_for_match(name)
        if org_key and (key in org_key or org_key in key):
            continue
        ordered = _ordered_sources(p.source_url, sources)
        src = _verified_in(name, ordered, NAME_MATCH_THRESHOLD)
        if src is None:
            continue
        quote = " ".join((p.quote or "").split())[:300] or None
        if quote and not verify_quote(quote, src.text)[0]:
            quote = None
        role = " ".join((p.role_raw or "").split())[:200] or None
        match = None
        if role and _verified_in(role, [src], NAME_MATCH_THRESHOLD) is not None:
            match = pack.match_title(country, role) if country.upper() in pack.countries else None
        elif quote and country.upper() in pack.countries:
            match = pack.match_title(country, quote)
            role = role or (match.title if match else None)
        email = normalise_email(p.email) if p.email else None
        if email and email not in {e.lower() for e in extract_emails(src.text)}:
            email = None
        people.append(
            PersonCandidate(
                full_name=name,
                name_latn=to_latin(name, lang) if lang else to_latin(name),
                name_key=key,
                name_keys=tuple(name_variant_keys(name, lang)),
                source_url=src.url,
                source_type="org_social" if src.channel in ("ig", "fb") else "org_site",
                role_raw=role,
                role_norm=match.title if match else None,
                persona_key=match.persona_key if match else None,
                role_tier=match.tier if match else None,
                email=email,
                quote=quote,
            )
        )
    return dedupe(people)


def dedupe(people: Sequence[PersonCandidate]) -> list[PersonCandidate]:
    """Merge candidates sharing a name key (Cyrillic/Latin twins, diacritic variants)."""
    merged: list[PersonCandidate] = []
    for cand in sorted(people, key=lambda c: c.rank):
        keys = {cand.name_key, *cand.name_keys}
        for i, prev in enumerate(merged):
            if keys & {prev.name_key, *prev.name_keys}:
                merged[i] = replace(
                    prev,
                    email=prev.email or cand.email,
                    quote=prev.quote or cand.quote,
                    name_keys=tuple(dict.fromkeys([*prev.name_keys, *cand.name_keys])),
                )
                break
        else:
            merged.append(cand)
    return merged
