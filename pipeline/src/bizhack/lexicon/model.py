"""Lexicon data models (condition, URL paths, personas, ICP map), YAML loaders and compile step.

Every term is compiled with the same `match_key` (normalise_for_match) used for documents, in
both dj modes (đ->dj and đ->d), so Cyrillic, Latin and ASCII-folded spellings share one key.
Condition terms ending in '$' are whole-word (no free suffix): 'dete$' must not hit 'detektiv'.
Inside a multi-word condition term, a word ending in '*' is a stem too ('activitat* pentru
copii', 'παιδικ* παραστασ'), for languages that inflect every word of a phrase (el, ro, bg
articles); terms without '*' compile exactly as before.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

from bizhack.normalise.text import DjMode

from .align import DJ_MODES, match_key
from .index import MIN_FREE_SUFFIX_LEN, STEM_MARK, IndexHit, TermIndex

# weak_only: a positive hit that can only ever give the 'weak' band (universal programmes every
# school or museum runs, such as 'Școala altfel' or 'Noaptea Muzeelor'): it never pairs with AUD or
# ACT and it cancels the AUD/ACT/STRONG hits it overlaps, like a NEG that still leaves a weak signal.
Kind = Literal["aud", "act", "strong", "neg", "weak_only"]
KINDS: tuple[Kind, ...] = ("aud", "act", "strong", "neg", "weak_only")
PageKind = Literal["events", "about", "contact", "team", "other"]
Tier = Literal["T1", "T2", "T3"]
IcpClass = Literal["public", "ngo_club", "private", "mixed"]
WHOLE_WORD_MARK = "$"

_TIER_RANK = {"T1": 0, "T2": 1, "T3": 2}
_PATH_SEP_RE = re.compile(r"[-_./+~]+")
_NACE_RE = re.compile(r"^\d{2}\.\d{2}$")
# National activity codes: dotted (BG KID '91.21', GR KAD '88.91' or '88.91.11') or CAEN '9121'.
_NATIONAL_CODE_RE = re.compile(r"^\d{2}(?:\.?\d{1,2}){1,3}$")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
MIN_STEM_LEN = 3
_OSM_TAG_RE = re.compile(r"^[a-z][a-z0-9_:]*=[^=\s]+$")


def default_lexicon_dir() -> Path:
    """$BIZHACK_LEXICON_DIR, else the repo's top-level lexicons/ directory."""
    env = os.environ.get("BIZHACK_LEXICON_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[4] / "lexicons"


def parse_term(term: str) -> tuple[str, bool]:
    """Split a lexicon term into (text, whole_word) using the trailing '$' marker."""
    t = term.strip()
    if t.endswith(WHOLE_WORD_MARK):
        return t[:-1].rstrip(), True
    return t, False


def term_keys(text: str) -> list[str]:
    """Distinct match keys of a term over both dj modes ('rođendan' -> rodjendan, rodendan)."""
    return list(dict.fromkeys(match_key(text, dj_mode=m) for m in DJ_MODES))


def _stem_pattern_key(text: str, dj_mode: DjMode) -> str:
    """Key of a term with inner-word stems: words normalised one by one, '*' kept on stems."""
    out: list[str] = []
    for raw in text.split():
        stem = raw.endswith(STEM_MARK)
        key = match_key(raw.rstrip(STEM_MARK), dj_mode=dj_mode)
        if not key:
            continue
        parts = key.split(" ")
        if stem:
            parts[-1] += STEM_MARK
        out.extend(parts)
    return " ".join(out)


def condition_term_keys(text: str) -> list[str]:
    """term_keys, plus '*' stem markers on inner words for stem-pattern terms."""
    if STEM_MARK not in text:
        return term_keys(text)
    return list(dict.fromkeys(_stem_pattern_key(text, m) for m in DJ_MODES))


def _check_stems(term: str, text: str) -> None:
    if STEM_MARK not in text:
        return
    words = text.split()
    for i, raw in enumerate(words):
        if STEM_MARK not in raw:
            continue
        if raw.rstrip(STEM_MARK) + STEM_MARK != raw or raw.count(STEM_MARK) != 1:
            raise ValueError(f"'{STEM_MARK}' is only allowed at the end of a word: {term!r}")
        if i == len(words) - 1:
            raise ValueError(
                f"'{STEM_MARK}' marks inner-word stems; the last word is already a stem: {term!r}"
            )
        if len(match_key(raw.rstrip(STEM_MARK)).replace(" ", "")) < MIN_STEM_LEN:
            raise ValueError(f"stems need at least {MIN_STEM_LEN} letters: {term!r}")


def path_keys(text: str) -> list[str]:
    """Keys for URL-path / anchor matching: separators become spaces, plus a glued form."""
    keys: list[str] = []
    for k in term_keys(_PATH_SEP_RE.sub(" ", text)):
        keys.append(k)
        if " " in k:
            keys.append(k.replace(" ", ""))
    return list(dict.fromkeys(keys))


def path_text_key(text: str) -> str:
    """Normalised form of a decoded URL path or anchor text for path-lexicon matching."""
    return match_key(_PATH_SEP_RE.sub(" ", text))


def _check_terms(terms: list[str], *, allow_marker: bool = True) -> list[str]:
    for term in terms:
        text, whole = parse_term(term) if allow_marker else (term.strip(), False)
        if WHOLE_WORD_MARK in text:
            raise ValueError(f"'{WHOLE_WORD_MARK}' is only allowed at the end of a term: {term!r}")
        if allow_marker:
            _check_stems(term, text)
        if not match_key(text):
            raise ValueError(f"term has no letters or digits: {term!r}")
    return terms


def _load_yaml(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping at the top level")
    return data


# --------------------------------------------------------------------------- conditions


class TermGroup(BaseModel):
    """Terms of one language/script group, by role (see Kind for weak_only)."""

    model_config = ConfigDict(extra="forbid")

    description: str = ""
    aud: list[str] = []
    act: list[str] = []
    strong: list[str] = []
    neg: list[str] = []
    weak_only: list[str] = []

    @field_validator("aud", "act", "strong", "neg", "weak_only")
    @classmethod
    def _terms_ok(cls, v: list[str]) -> list[str]:
        return _check_terms(v)


class Condition(BaseModel):
    """A prefilter condition: AUD/ACT/STRONG/NEG terms per language group."""

    model_config = ConfigDict(extra="forbid")

    key: str
    version: int = Field(ge=1)
    description: str
    window_tokens: int = Field(default=25, ge=1)
    groups: dict[str, TermGroup]
    country_groups: dict[str, list[str]] = {}

    @model_validator(mode="after")
    def _groups_ok(self) -> Condition:
        if not self.groups:
            raise ValueError("condition needs at least one term group")
        for country, names in self.country_groups.items():
            unknown = sorted(set(names) - set(self.groups))
            if unknown:
                raise ValueError(f"country_groups[{country}] references unknown groups {unknown}")
        return self


class CompiledTerm(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    term: str
    kind: Kind
    whole_word: bool
    group: str


class CompiledCondition(BaseModel):
    """Deduplicated (key, kind) terms ready for the matcher; `fingerprint` identifies the build."""

    model_config = ConfigDict(frozen=True)

    key: str
    version: int
    window_tokens: int
    groups: tuple[str, ...]
    terms: tuple[CompiledTerm, ...]
    fingerprint: str


def load_condition(path: str | Path) -> Condition:
    return Condition.model_validate(_load_yaml(path))


def compile_condition(
    condition: Condition, *, groups: list[str] | None = None, country: str | None = None
) -> CompiledCondition:
    """Normalise every term (both dj modes) and dedupe on (key, kind).

    Selects `groups`, else the country's `country_groups`, else all groups. When the same key
    appears with and without the '$' marker, whole-word wins (the marker is a collision guard).
    Stem-pattern terms keep their '*' markers in the key ('activitat* pentru copii').
    """
    if groups is None and country is not None:
        try:
            groups = condition.country_groups[country.upper()]
        except KeyError:
            raise ValueError(f"condition {condition.key!r} has no groups for country {country!r}") from None
    selected = list(groups) if groups is not None else list(condition.groups)
    unknown = sorted(set(selected) - set(condition.groups))
    if unknown:
        raise ValueError(f"unknown term groups {unknown}")

    merged: dict[tuple[str, Kind], CompiledTerm] = {}
    for gname in selected:
        group = condition.groups[gname]
        for kind in KINDS:
            for raw in getattr(group, kind):
                text, whole = parse_term(raw)
                for key in condition_term_keys(text):
                    whole_key = whole or len(key) < MIN_FREE_SUFFIX_LEN
                    prev = merged.get((key, kind))
                    if prev is None:
                        merged[(key, kind)] = CompiledTerm(
                            key=key, term=text, kind=kind, whole_word=whole_key, group=gname
                        )
                    elif whole_key and not prev.whole_word:
                        merged[(key, kind)] = prev.model_copy(update={"whole_word": True})

    terms = tuple(merged.values())
    payload = json.dumps(
        [
            condition.key,
            condition.version,
            condition.window_tokens,
            sorted((t.kind, t.key, t.whole_word) for t in terms),
        ],
        ensure_ascii=False,
    )
    return CompiledCondition(
        key=condition.key,
        version=condition.version,
        window_tokens=condition.window_tokens,
        groups=tuple(selected),
        terms=terms,
        fingerprint=hashlib.sha256(payload.encode()).hexdigest()[:16],
    )


# --------------------------------------------------------------------------- URL paths


class PathCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: PageKind
    weight: float
    description: str = ""
    terms: list[str]

    @field_validator("terms")
    @classmethod
    def _terms_ok(cls, v: list[str]) -> list[str]:
        return _check_terms(v, allow_marker=False)


class PathLexicon(BaseModel):
    """URL-path / anchor-text hint terms grouped into weighted categories."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    description: str = ""
    depth_penalty: float = Field(default=0.15, ge=0)
    recency_weight: float = Field(default=1.0, ge=0)
    recency_days: int = Field(default=365, ge=1)
    exclude_extensions: list[str] = []
    categories: dict[str, PathCategory]

    _index: TermIndex[str] = PrivateAttr()

    def model_post_init(self, context: Any, /) -> None:
        self._index = TermIndex(
            (key, name, False)
            for name, cat in self.categories.items()
            for t in cat.terms
            for key in path_keys(t)
        )

    def categories_in(self, text: str) -> set[str]:
        """Category names whose terms occur in a decoded URL path or anchor text."""
        return {h.payload for h in self._index.scan(path_text_key(text))}


def load_paths(path: str | Path) -> PathLexicon:
    return PathLexicon.model_validate(_load_yaml(path))


# --------------------------------------------------------------------------- personas


class Persona(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier: Tier
    description: str = ""
    titles: list[str]

    @field_validator("titles")
    @classmethod
    def _titles_ok(cls, v: list[str]) -> list[str]:
        return _check_terms(v, allow_marker=False)


class CountryPersonas(BaseModel):
    model_config = ConfigDict(extra="forbid")

    personas: dict[str, Persona]
    excluded_titles: list[str] = []

    @model_validator(mode="after")
    def _no_ambiguous_titles(self) -> CountryPersonas:
        owner: dict[str, str] = {}
        sources = [(k, t) for k, p in self.personas.items() for t in p.titles]
        sources += [("<excluded>", t) for t in self.excluded_titles]
        for persona_key, title in sources:
            for key in term_keys(title):
                prev = owner.setdefault(key, persona_key)
                if prev != persona_key:
                    raise ValueError(f"title {title!r} maps to both {prev!r} and {persona_key!r}")
        return self


class PersonaMatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    persona_key: str
    tier: Tier
    title: str


class PersonaPack(BaseModel):
    """Localised (gendered, Cyrillic) decision-maker titles per country -> persona key + tier."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    description: str = ""
    countries: dict[str, CountryPersonas]

    _indexes: dict[str, TermIndex[tuple[str | None, str]]] = PrivateAttr(default_factory=dict)

    @field_validator("countries", mode="before")
    @classmethod
    def _upper_countries(cls, v: Any) -> Any:
        return {str(k).upper(): c for k, c in v.items()} if isinstance(v, dict) else v

    def model_post_init(self, context: Any, /) -> None:
        for country, pack in self.countries.items():
            entries: list[tuple[str, tuple[str | None, str], bool]] = []
            for pkey, persona in pack.personas.items():
                entries += [(k, (pkey, t), False) for t in persona.titles for k in term_keys(t)]
            entries += [(k, (None, t), False) for t in pack.excluded_titles for k in term_keys(t)]
            self._indexes[country] = TermIndex(entries)

    def match_title(self, country: str, role: str) -> PersonaMatch | None:
        """Persona for a raw role string: the longest matching title wins (ties: non-excluded,
        then higher tier, then earliest). None if nothing matches or the winner is excluded."""
        index = self._indexes.get(country.upper())
        if index is None:
            raise ValueError(f"no personas for country {country!r}")
        pack = self.countries[country.upper()]

        def rank(h: IndexHit[tuple[str | None, str]]) -> tuple[int, bool, int, int]:
            pkey = h.payload[0]
            tier = _TIER_RANK[pack.personas[pkey].tier] if pkey else 3
            return (h.key_end - h.start, pkey is not None, -tier, -h.start)

        hits = index.scan(match_key(role))
        if not hits:
            return None
        pkey, title = max(hits, key=rank).payload
        if pkey is None:
            return None
        return PersonaMatch(persona_key=pkey, tier=pack.personas[pkey].tier, title=title)


def load_personas(path: str | Path) -> PersonaPack:
    return PersonaPack.model_validate(_load_yaml(path))


# --------------------------------------------------------------------------- ICP map


class NationalCodes(BaseModel):
    """One country's activity codes for an ICP, per classification version.

    BG KID-2008 / KID-2025 and GR KAD 2008 / KAD 2025 follow NACE Rev. 2 / Rev. 2.1 (GR KAD codes
    extend the NACE class with national sub-codes, so match them by prefix); RO CAEN Rev.2 / Rev.3
    codes are 4 digits without a dot and the same code can mean different things in different
    versions (9111), so always key on (code, version).
    """

    model_config = ConfigDict(extra="forbid")

    scheme: str
    versions: dict[str, list[str]]
    notes: str = ""

    @field_validator("versions")
    @classmethod
    def _codes_ok(cls, v: dict[str, list[str]]) -> dict[str, list[str]]:
        if not v or not all(v.values()):
            raise ValueError("national codes need at least one version with codes")
        bad = [c for codes in v.values() for c in codes if not _NATIONAL_CODE_RE.match(c)]
        if bad:
            raise ValueError(f"national codes must look like '91.21', '88.91.11' or '9121': {bad}")
        return v

    def all_codes(self) -> list[str]:
        """Codes of every version, deduplicated, in YAML order."""
        return list(dict.fromkeys(c for codes in self.versions.values() for c in codes))


class IcpEntry(BaseModel):
    """Source selectors for one ICP. Category hints must be validated against the live sources
    (DataForSEO Categories Aggregation counts, the pinned Overture release) before use."""

    model_config = ConfigDict(extra="forbid")

    label: str
    icp_class: IcpClass
    nace: list[str]
    nace_too_broad: bool = False
    osm_tags: list[str] = []
    dataforseo_categories: list[str] = []
    overture_categories: list[str] = []
    name_terms: list[str] = []
    notes: str = ""
    national_codes: dict[str, NationalCodes] = {}

    _names: TermIndex[str] = PrivateAttr()

    @field_validator("national_codes", mode="before")
    @classmethod
    def _upper_codes(cls, v: Any) -> Any:
        if not isinstance(v, dict):
            return v
        out = {str(k).upper(): c for k, c in v.items()}
        bad = [k for k in out if not _COUNTRY_RE.match(k)]
        if bad:
            raise ValueError(f"national_codes keys must be ISO 3166 alpha-2 codes: {bad}")
        return out

    @field_validator("nace")
    @classmethod
    def _nace_ok(cls, v: list[str]) -> list[str]:
        bad = [c for c in v if not _NACE_RE.match(c)]
        if bad:
            raise ValueError(f"NACE codes must look like '85.10': {bad}")
        return v

    @field_validator("osm_tags")
    @classmethod
    def _osm_ok(cls, v: list[str]) -> list[str]:
        bad = [t for t in v if not _OSM_TAG_RE.match(t)]
        if bad:
            raise ValueError(f"OSM tags must look like 'key=value': {bad}")
        return v

    @field_validator("name_terms")
    @classmethod
    def _names_ok(cls, v: list[str]) -> list[str]:
        return _check_terms(v, allow_marker=False)

    def model_post_init(self, context: Any, /) -> None:
        self._names = TermIndex((k, t, True) for t in self.name_terms for k in term_keys(t))

    def matches_name(self, name: str) -> bool:
        """True if an org name contains one of `name_terms` as whole words (any script)."""
        return bool(self._names.scan(match_key(name)))

    def activity_codes(self, country: str, version: str | None = None) -> list[str]:
        """The country's national codes (one version, or all versions), else the NACE codes."""
        nc = self.national_codes.get(country.upper())
        if nc is None:
            return list(self.nace)
        if version is None:
            return nc.all_codes()
        try:
            return list(nc.versions[version])
        except KeyError:
            raise ValueError(f"no {version!r} codes for {country!r}; have {sorted(nc.versions)}") from None


class IcpMap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    description: str = ""
    nace_revision: str = "2"
    icps: dict[str, IcpEntry]


def load_icp_map(path: str | Path) -> IcpMap:
    return IcpMap.model_validate(_load_yaml(path))
