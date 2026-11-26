"""Country pack models, the YAML loader and cross-file consistency checks.

A CountryPack is everything country-specific the pipeline needs that is not code: languages and
scripts, the phone region, which condition lexicon groups and persona pack apply, free-mail and
shared institutional domains, registry ID schemes, registry sources, event portals, the evidence
channel order per ICP class, egress hints and Google Maps search terms per ICP. The data lives in
lexicons/countries.yaml; `check_country_packs` verifies it against the other lexicon files.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bizhack.lexicon.model import IcpClass, default_lexicon_dir
from bizhack.normalise.text import Lang as NormaliseLang
from bizhack.normalise.text import detect_script, normalise_for_match

SourceKind = Literal["bulk", "per_entity_api", "headless", "open_data"]
Channel = Literal["website", "facebook", "instagram", "tiktok"]
ChannelMode = Literal["website_first", "fb_first", "ig_first", "tiktok_first"]
LinkedInStrength = Literal["strong", "moderate", "weak", "very_weak"]
Exposes = Literal["organiser", "venue", "producer_text", "unknown"]
ScriptCode = Literal["Latn", "Cyrl", "Grek"]
DomainClass = Literal["freemail", "shared_institutional"]

ICP_CLASSES: tuple[str, ...] = ("public", "ngo_club", "private", "mixed")
SOURCE_KINDS: tuple[str, ...] = ("bulk", "per_entity_api", "headless", "open_data")
COUNTRIES_FILE = "countries.yaml"

# Pack main language (ISO 639) -> normalise `lang` (transliteration table / name rules);
# tests/test_integration_contracts.py checks the values are normalise.text.LANGS.
_NORMALISE_LANG: dict[str, NormaliseLang] = {
    "sr": "sr",
    "cnr": "me",
    "mk": "mk",
    "bg": "bg",
    "el": "el",
    "ro": "ro",
}

_MODE = {
    "website": "website_first",
    "facebook": "fb_first",
    "instagram": "ig_first",
    "tiktok": "tiktok_first",
}
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_LANG_RE = re.compile(r"^[a-z]{2,3}$")
_TAG_RE = re.compile(r"^(?P<lang>[a-z]{2,3})(?:-(?P<script>[A-Z][a-z]{3}))?$")
_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_SCHEME_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,31}$")  # org_identifier.scheme CHECK in the init migration
_HOST_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$")
_REGION_RE = re.compile(r"^(?:[A-Z]{2}|EU|BALKAN|ANY)$")


def _unique(values: list[str], what: str) -> list[str]:
    dupes = sorted({v for v in values if values.count(v) > 1})
    if dupes:
        raise ValueError(f"duplicate {what}: {dupes}")
    return values


def _hosts(values: list[str], what: str) -> list[str]:
    bad = [v for v in values if not _HOST_RE.match(v)]
    if bad:
        raise ValueError(f"{what} must be lower-case host names: {bad}")
    return _unique(values, what)


def _url(value: str) -> str:
    if not _URL_RE.match(value):
        raise ValueError(f"not an http(s) URL: {value!r}")
    return value


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LocalName(_Frozen):
    en: str = Field(min_length=1)
    native: str = Field(min_length=1)
    native_alt: list[str] = []


class IdScheme(_Frozen):
    """An org_identifier.scheme used in this country (golden merge key)."""

    scheme: str
    label: str = Field(min_length=1)

    @field_validator("scheme")
    @classmethod
    def _scheme_ok(cls, v: str) -> str:
        if not _SCHEME_RE.match(v):
            raise ValueError(f"scheme must match {_SCHEME_RE.pattern}: {v!r}")
        return v


class RegistrySource(_Frozen):
    """A register or official list. kind: bulk (full dump / list pages), per_entity_api (one entity
    per call), headless (web UI needing a browser: APEX, captcha, JS challenge) or open_data (an
    open-data portal dataset). gives_persons: named representatives / heads are in the source."""

    key: str
    name: str = Field(min_length=1)
    kind: SourceKind
    url: str
    gives_persons: bool
    licence: str = Field(min_length=1)
    refresh: str = ""
    icps: list[str] = []
    notes: str = ""

    @field_validator("key")
    @classmethod
    def _key_ok(cls, v: str) -> str:
        if not _KEY_RE.match(v):
            raise ValueError(f"registry source key must be snake_case: {v!r}")
        return v

    @field_validator("url")
    @classmethod
    def _url_ok(cls, v: str) -> str:
        return _url(v)


class EventPortal(_Frozen):
    """A reverse-discovery portal; `exposes` says which party its listings name."""

    name: str = Field(min_length=1)
    url: str
    exposes: Exposes = "unknown"
    notes: str = ""

    @field_validator("url")
    @classmethod
    def _url_ok(cls, v: str) -> str:
        return _url(v)


class ChannelPriority(_Frozen):
    """Evidence channel order per ICP class, with per-ICP overrides (S5/S8 crawl order)."""

    by_class: dict[IcpClass, list[Channel]]
    by_icp: dict[str, list[Channel]] = {}
    linkedin: LinkedInStrength
    reach_millions: dict[str, float] = {}
    notes: str = ""

    @model_validator(mode="after")
    def _orders_ok(self) -> ChannelPriority:
        missing = sorted(set(ICP_CLASSES) - set(self.by_class))
        if missing:
            raise ValueError(f"channel_priority.by_class is missing ICP classes {missing}")
        for where, order in [*self.by_class.items(), *self.by_icp.items()]:
            if not order:
                raise ValueError(f"empty channel order for {where!r}")
            _unique(list(order), f"channels for {where!r}")
        bad = sorted(k for k, v in self.reach_millions.items() if v <= 0)
        if bad:
            raise ValueError(f"reach_millions must be positive: {bad}")
        return self

    def order(self, icp_key: str | None, icp_class: str) -> list[Channel]:
        """Channel order for an ICP: the per-ICP override, else the ICP class default."""
        if icp_key is not None and icp_key in self.by_icp:
            return list(self.by_icp[icp_key])
        try:
            return list(self.by_class[icp_class])  # type: ignore[index]
        except KeyError:
            raise ValueError(f"unknown ICP class {icp_class!r}; expected one of {ICP_CLASSES}") from None

    def mode(self, icp_key: str | None, icp_class: str) -> ChannelMode:
        """'website_first' / 'fb_first' / 'ig_first' / 'tiktok_first' from the first channel."""
        return _MODE[self.order(icp_key, icp_class)[0]]  # type: ignore[return-value]


class EgressHint(_Frozen):
    """Where fetchers should run from. region: ISO code, 'EU', 'BALKAN' or 'ANY'; required: key
    sources fail without that egress. Host lists: blocked / refused from non-regional IPs, needing a
    headless browser (captcha, Cloudflare, JS challenge), and needing per-host TLS options."""

    region: str
    required: bool
    blocked_hosts: list[str] = []
    browser_hosts: list[str] = []
    tls_hosts: list[str] = []
    notes: str = ""

    @field_validator("region")
    @classmethod
    def _region_ok(cls, v: str) -> str:
        if not _REGION_RE.match(v):
            raise ValueError(f"egress region must be an ISO code, EU, BALKAN or ANY: {v!r}")
        return v

    @field_validator("blocked_hosts", "browser_hosts", "tls_hosts")
    @classmethod
    def _hosts_ok(cls, v: list[str]) -> list[str]:
        return _hosts(v, "egress hosts")


class Area(_Frozen):
    """A discovery area (city / municipality) for S1 Google Maps sweeps.

    key: snake_case ASCII id (stable; stored in campaign specs). native: the name in the pack's main
    language and main script (Нови Сад, Αθήνα, București). latn: the Latin-script form (Novi Sad,
    Athina = ELOT 743, Sofia = Streamlined 2009); equal to native for Latin-script packs. en: the
    English name (Belgrade, Athens, Bucharest). alt: other names locals or minorities use (other
    script, Hungarian / Albanian / Italian names, old names), for matching only.
    """

    key: str
    en: str = Field(min_length=1)
    native: str = Field(min_length=1)
    latn: str = Field(min_length=1)
    alt: list[str] = []

    @field_validator("key")
    @classmethod
    def _key_ok(cls, v: str) -> str:
        if not _KEY_RE.match(v):
            raise ValueError(f"area key must be snake_case ASCII: {v!r}")
        return v

    @field_validator("latn", "en")
    @classmethod
    def _latin_ok(cls, v: str) -> str:
        if detect_script(v) != "Latn":
            raise ValueError(f"area name must be in Latin script: {v!r}")
        return v

    @property
    def names(self) -> list[str]:
        """Every name of the area (native, Latin, English, alternatives), deduplicated."""
        return list(dict.fromkeys([self.native, self.latn, self.en, *self.alt]))


class CountryPack(_Frozen):
    """Everything country-specific for one selectable country (see lexicons/countries.yaml)."""

    code: str
    name: LocalName
    languages: list[str] = Field(min_length=1)
    scripts: list[ScriptCode] = Field(min_length=1)
    phone_region: str
    lexicon_groups: list[str] = Field(min_length=1)
    date_languages: list[str] = Field(min_length=1)
    persona_pack: str
    freemail_extra: list[str]
    shared_institutional_domains: list[str]
    id_schemes: list[IdScheme] = Field(min_length=1)
    registry_sources: list[RegistrySource] = Field(min_length=1)
    event_portals: list[EventPortal]
    channel_priority: ChannelPriority
    egress_hint: EgressHint
    maps_search_terms: dict[str, dict[str, list[str]]] = Field(min_length=1)
    areas: list[Area] = []
    legal_note: str = ""
    notes: str = ""

    @field_validator("code", "phone_region")
    @classmethod
    def _country_ok(cls, v: str) -> str:
        if not _COUNTRY_RE.match(v):
            raise ValueError(f"must be an upper-case ISO 3166 alpha-2 code: {v!r}")
        return v

    @field_validator("languages", "date_languages")
    @classmethod
    def _langs_ok(cls, v: list[str]) -> list[str]:
        bad = [x for x in v if not _LANG_RE.match(x)]
        if bad:
            raise ValueError(f"language codes must be ISO 639 (2-3 lower-case letters): {bad}")
        return _unique(v, "languages")

    @field_validator("scripts", "lexicon_groups")
    @classmethod
    def _unique_ok(cls, v: list[str]) -> list[str]:
        return _unique(v, "entries")

    @field_validator("freemail_extra", "shared_institutional_domains")
    @classmethod
    def _domains_ok(cls, v: list[str]) -> list[str]:
        return _hosts(v, "domains")

    @model_validator(mode="after")
    def _pack_ok(self) -> CountryPack:
        overlap = sorted(set(self.freemail_extra) & set(self.shared_institutional_domains))
        if overlap:
            raise ValueError(f"{self.code}: domains are both free-mail and shared institutional: {overlap}")
        schemes = [s.scheme for s in self.id_schemes]
        _unique(schemes, "id schemes")
        foreign = [s for s in schemes if not s.startswith(f"{self.code}_")]
        if foreign:
            raise ValueError(f"{self.code}: id schemes must start with '{self.code}_': {foreign}")
        _unique([s.key for s in self.registry_sources], "registry source keys")
        self._check_maps_terms()
        self._check_areas()
        return self

    def _check_areas(self) -> None:
        _unique([a.key for a in self.areas], f"{self.code} area keys")
        owner: dict[str, str] = {}
        for area in self.areas:
            if detect_script(area.native) != self.main_script:
                raise ValueError(
                    f"{self.code}: area {area.key!r} native name {area.native!r} is not in the main "
                    f"script {self.main_script!r}"
                )
            for name in area.names:
                if detect_script(name) not in self.scripts:
                    raise ValueError(f"{self.code}: area {area.key!r} name {name!r} uses a foreign script")
                key = normalise_for_match(name)
                prev = owner.setdefault(key, area.key)
                if prev != area.key:
                    raise ValueError(
                        f"{self.code}: area name {name!r} belongs to both {prev!r} and {area.key!r}"
                    )

    def _check_maps_terms(self) -> None:
        for icp, by_tag in self.maps_search_terms.items():
            main = [
                term
                for tag, terms in by_tag.items()
                if (m := _TAG_RE.match(tag)) and m["lang"] == self.main_language
                for term in terms
            ]
            if not any(detect_script(t) == self.main_script for t in main):
                raise ValueError(
                    f"{self.code}: maps_search_terms[{icp!r}] has no {self.main_language!r} terms "
                    f"in the main script {self.main_script!r}"
                )
            for tag, terms in by_tag.items():
                m = _TAG_RE.match(tag)
                if m is None:
                    raise ValueError(f"{self.code}: bad language tag {tag!r} (use 'lang' or 'lang-Script')")
                if m["lang"] not in self.languages:
                    raise ValueError(f"{self.code}: maps tag {tag!r} is not one of the pack's languages")
                if not terms or any(not t.strip() for t in terms):
                    raise ValueError(
                        f"{self.code}: maps_search_terms[{icp!r}][{tag!r}] needs non-empty terms"
                    )
                for term in terms:
                    script = detect_script(term)
                    want = m["script"]
                    if (want and script != want) or script not in self.scripts:
                        raise ValueError(
                            f"{self.code}: maps term {term!r} ({tag}) is in script {script!r}, "
                            f"expected {want or self.scripts}"
                        )

    # ------------------------------------------------------------------ accessors

    @property
    def main_language(self) -> str:
        return self.languages[0]

    @property
    def main_script(self) -> str:
        return self.scripts[0]

    def maps_terms(self, icp_key: str, *, languages: list[str] | None = None) -> list[str]:
        """Maps search terms for an ICP (all tags, or only tags of `languages`), deduplicated."""
        try:
            by_tag = self.maps_search_terms[icp_key]
        except KeyError:
            raise ValueError(f"{self.code} has no maps_search_terms for ICP {icp_key!r}") from None
        wanted = set(languages) if languages is not None else None
        terms = [
            t for tag, ts in by_tag.items() if wanted is None or tag.split("-", 1)[0] in wanted for t in ts
        ]
        return list(dict.fromkeys(terms))

    def area(self, name: str) -> Area:
        """An area by key or by any of its names, in any script or spelling ('novi_sad', 'Нови Сад',
        'Novi Sad', 'novi sad', 'Újvidék'). Raises ValueError for unknown areas."""
        wanted = name.strip()
        for a in self.areas:
            if a.key == wanted:
                return a
        key = normalise_for_match(wanted)
        for a in self.areas:
            if any(normalise_for_match(n) == key for n in a.names):
                return a
        raise ValueError(f"{self.code} has no area {name!r}; have {[a.key for a in self.areas]}")

    def top_areas(self, n: int) -> list[Area]:
        """The n most populous areas (the YAML lists them largest first)."""
        return list(self.areas[: max(n, 0)])

    def source(self, key: str) -> RegistrySource:
        for s in self.registry_sources:
            if s.key == key:
                return s
        raise ValueError(f"{self.code} has no registry source {key!r}")

    def sources_for(self, icp_key: str) -> list[RegistrySource]:
        """Registry sources that seed an ICP."""
        return [s for s in self.registry_sources if icp_key in s.icps]

    def person_sources(self) -> list[RegistrySource]:
        """Sources that name representatives / heads (S9 step 1)."""
        return [s for s in self.registry_sources if s.gives_persons]

    def channel_order(self, icp_key: str | None, icp_class: str) -> list[Channel]:
        return self.channel_priority.order(icp_key, icp_class)

    def channel_mode(self, icp_key: str | None, icp_class: str) -> ChannelMode:
        return self.channel_priority.mode(icp_key, icp_class)

    def domain_class(self, domain: str) -> DomainClass | None:
        """'freemail' / 'shared_institutional' when `domain` is, or is under, a listed domain
        ('her.forthnet.gr' -> freemail, 'nip-x.thess.sch.gr' -> shared_institutional). The most
        specific listed suffix wins: 'guest.arnes.si' is free-mail under the shared arnes.si."""
        labels = domain.strip().lower().rstrip(".").split(".")
        shared, freemail = set(self.shared_institutional_domains), set(self.freemail_extra)
        for i in range(len(labels) - 1):  # longest suffix first
            suffix = ".".join(labels[i:])
            if suffix in freemail:
                return "freemail"
            if suffix in shared:
                return "shared_institutional"
        return None

    @property
    def normalise_lang(self) -> NormaliseLang | None:
        """The `lang` to pass to bizhack.normalise / bizhack.email for this country's names and text
        (to_latin, name_keys, split_person_name, classify_email, candidates, infer_pattern), or None
        when the default handling applies. Pack languages are ISO 639 codes, so Montenegrin 'cnr'
        maps to normalise's 'me'; Latin-script main languages (hr, bs, sl, sq) give None."""
        return _NORMALISE_LANG.get(self.main_language)


class CountryPackFile(_Frozen):
    version: int = Field(ge=1)
    description: str = ""
    countries: dict[str, CountryPack] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _codes_from_keys(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("countries"), dict):
            countries = {}
            for key, pack in data["countries"].items():
                key = str(key).upper()
                if isinstance(pack, dict):
                    pack = {"code": key, **pack}
                countries[key] = pack
            data = {**data, "countries": countries}
        return data

    @model_validator(mode="after")
    def _keys_match(self) -> CountryPackFile:
        bad = sorted(k for k, p in self.countries.items() if p.code != k)
        if bad:
            raise ValueError(f"country keys and codes differ: {bad}")
        return self


# ---------------------------------------------------------------------- loading


def default_countries_path() -> Path:
    return default_lexicon_dir() / COUNTRIES_FILE


def load_country_file(path: str | Path | None = None) -> CountryPackFile:
    p = Path(path) if path is not None else default_countries_path()
    with p.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{p}: expected a YAML mapping at the top level")
    return CountryPackFile.model_validate(data)


@cache
def _cached(path: Path) -> Mapping[str, CountryPack]:
    return MappingProxyType(dict(load_country_file(path).countries))


def load_country_packs(path: str | Path | None = None) -> Mapping[str, CountryPack]:
    """All country packs keyed by ISO code (read-only mapping, cached per resolved path)."""
    p = Path(path) if path is not None else default_countries_path()
    return _cached(p.resolve())


def get_pack(code: str, *, path: str | Path | None = None) -> CountryPack:
    """The pack for one country code ('rs' and 'RS' both work)."""
    packs = load_country_packs(path)
    try:
        return packs[code.strip().upper()]
    except KeyError:
        raise ValueError(f"no country pack for {code!r}; have {sorted(packs)}") from None


def country_codes(path: str | Path | None = None) -> list[str]:
    return list(load_country_packs(path))


# ---------------------------------------------------------------------- cross-file checks


def check_country_packs(
    packs: Mapping[str, CountryPack] | None = None,
    *,
    lexicon_dir: str | Path | None = None,
    condition_key: str = "kids_family_events",
) -> list[str]:
    """Problems between countries.yaml and the other lexicon files (empty list = consistent).

    lexicon_groups must equal the condition's country_groups; persona_pack must exist in
    personas.yaml; maps_search_terms must cover exactly the ICP keys of icp_nace.yaml; registry and
    channel ICP references must exist; phone_region must be a normalise.phone TARGET_REGION; shared
    institutional domains must be shared hosts for normalise.web.site_key and registered for that
    country in bizhack.email.institutional; free-mail domains must be free-mail for bizhack.email;
    and every pack script must be used by at least one maps term.
    """
    from bizhack.email.institutional import shared_institution
    from bizhack.email.lexicons import is_freemail_domain
    from bizhack.lexicon.model import load_condition, load_icp_map, load_personas
    from bizhack.normalise.phone import TARGET_REGIONS
    from bizhack.normalise.web import is_shared_host

    packs = load_country_packs() if packs is None else packs
    lex = Path(lexicon_dir) if lexicon_dir is not None else default_lexicon_dir()
    condition = load_condition(lex / "conditions" / f"{condition_key}.yaml")
    personas = load_personas(lex / "personas.yaml")
    icp_keys = set(load_icp_map(lex / "icp_nace.yaml").icps)

    problems: list[str] = []
    for code, pack in packs.items():
        groups = condition.country_groups.get(code)
        if groups != pack.lexicon_groups:
            problems.append(f"{code}: lexicon_groups {pack.lexicon_groups} != {condition_key} {groups}")
        if pack.persona_pack.upper() not in personas.countries:
            problems.append(f"{code}: persona_pack {pack.persona_pack!r} not in personas.yaml")
        maps_icps = set(pack.maps_search_terms)
        if maps_icps != icp_keys:
            missing, extra = sorted(icp_keys - maps_icps), sorted(maps_icps - icp_keys)
            problems.append(f"{code}: maps_search_terms ICPs missing {missing}, unknown {extra}")
        for s in pack.registry_sources:
            unknown = sorted(set(s.icps) - icp_keys)
            if unknown:
                problems.append(f"{code}: registry source {s.key!r} references unknown ICPs {unknown}")
        unknown = sorted(set(pack.channel_priority.by_icp) - icp_keys)
        if unknown:
            problems.append(f"{code}: channel_priority.by_icp references unknown ICPs {unknown}")
        if pack.phone_region not in TARGET_REGIONS:
            problems.append(f"{code}: phone_region {pack.phone_region!r} not in normalise TARGET_REGIONS")
        for domain in pack.shared_institutional_domains:
            if not is_shared_host(domain):
                problems.append(f"{code}: {domain!r} is not a shared host in normalise.web.SHARED_HOSTS")
            entry = shared_institution(domain)
            if entry is None or entry.country != code:
                problems.append(f"{code}: {domain!r} is not a {code} shared domain in email.institutional")
        for domain in pack.freemail_extra:
            if not is_freemail_domain(domain):
                problems.append(f"{code}: {domain!r} is not free-mail for email.lexicons.is_freemail_domain")
        used = {
            detect_script(t)
            for by_tag in pack.maps_search_terms.values()
            for ts in by_tag.values()
            for t in ts
        }
        unused = [s for s in pack.scripts if s not in used]
        if unused:
            problems.append(f"{code}: no maps_search_terms in scripts {unused}")
    missing_countries = sorted(set(condition.country_groups) - set(packs))
    if missing_countries:
        problems.append(f"{condition_key} has country_groups without a country pack: {missing_countries}")
    return problems
