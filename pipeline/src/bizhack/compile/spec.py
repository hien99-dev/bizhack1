"""S0-lite campaign compile: campaign -> versioned campaign_spec, from the repo YAML (no LLM by default).

The spec keeps the web console's campaign_spec shape (web/lib/types.ts CampaignSpec) and adds what
the pipeline stages read:

- icp_mapping[icp]: label, icp_class, nace, national_codes, osm_tags, dataforseo / overture
  categories, name_terms, registry_selectors (registry source keys), maps_search_terms (per
  language tag, every script) + maps_terms (flat, main language first), channel_order / mode.
- lexicon: the condition preview for the UI plus ``compiled`` (every compiled term, so S6 rebuilds
  the exact matcher with ``matcher_from_spec``), ``fingerprint`` and optional ``extra_terms``.
- rubric: the qualification rules (S7) as structured fields and one rendered ``text``.
- persona_map: localised titles of the campaign personas for the country (S9).
- prior_weights: S4 release prior weights (bizhack.discovery.candidate).
- feasibility: UI estimate fields plus ``discovery`` = {areas, max_places, language, ...}, the S1
  plan (campaign_spec has no areas column, so the plan lives here).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from bizhack.countries import Area, CountryPack, get_pack
from bizhack.lexicon import (
    CompiledCondition,
    CompiledTerm,
    ConditionMatcher,
    compile_condition,
    default_lexicon_dir,
    load_condition,
    load_icp_map,
    load_personas,
)
from bizhack.lexicon.model import condition_term_keys, parse_term
from bizhack.normalise import normalise_for_match, to_latin

COMPILER = "bizhack.compile/1"
DEFAULT_CONDITION_KEY = "kids_family_events"
# campaign.max_places is the cap per actor run (area x ICP); null = no cap, i.e. this ceiling, and
# the discovery budget (DISCOVERY_BUDGET_SHARE of campaign.budget_usd unless levers set it) decides.
MAX_PLACES_CEILING = 5000
DISCOVERY_BUDGET_SHARE = 0.4
PREVIEW_TERMS = 12
# Discovery cost per place (kaix route: place event + compute) for the feasibility estimate.
EST_DISCOVERY_USD_PER_PLACE = 0.00018
EXTRA_GROUP = "llm_extra"
# Google Maps language per pack main language when Google has no code for it.
_MAPS_LANGUAGE = {"cnr": "sr"}


class ExtraTerms(BaseModel):
    """LLM-suggested lexicon additions (local language, any script); merged as group 'llm_extra'."""

    aud: list[str] = Field(default_factory=list, max_length=40)
    act: list[str] = Field(default_factory=list, max_length=40)
    strong: list[str] = Field(default_factory=list, max_length=40)
    neg: list[str] = Field(default_factory=list, max_length=40)


@lru_cache(maxsize=32)
def _cached(kind: str, path: str, mtime_ns: int) -> Any:
    loader = {"condition": load_condition, "icp": load_icp_map, "personas": load_personas}[kind]
    return loader(path)


def _load(kind: str, path: Path) -> Any:
    """Lexicon files parsed once per (path, mtime): a compile reads three YAML files."""
    return _cached(kind, str(path), path.stat().st_mtime_ns)


def maps_language(pack: CountryPack) -> str:
    return _MAPS_LANGUAGE.get(pack.main_language, pack.main_language)


def _campaign_value(campaign: Mapping[str, Any], key: str) -> Any:
    """A setting from a campaign column, else from campaign.levers (jsonb), else None."""
    if campaign.get(key) not in (None, "", []):
        return campaign[key]
    levers = campaign.get("levers")
    if isinstance(levers, Mapping) and levers.get(key) not in (None, "", []):
        return levers[key]
    return None


def area_from_text(pack: CountryPack, text: str) -> tuple[Area, bool]:
    """(area, known): a pack area by key or any name/script, else an ad-hoc area for the typed name
    (campaign.areas is free text from the console, e.g. a town that is not in the pack's list)."""
    try:
        return pack.area(text), True
    except ValueError:
        pass
    name = " ".join(str(text).split())
    if not name:
        raise ValueError("empty area name")
    latn = to_latin(name, pack.normalise_lang)
    key = re.sub(r"[^a-z0-9]+", "_", normalise_for_match(latn, greek="elot")).strip("_") or "area"
    if not key[0].isalpha():
        key = f"a_{key}"
    return Area(key=key, en=latn, native=name, latn=latn), False


_AREA_FIELDS = frozenset(Area.model_fields)


def resolve_areas(pack: CountryPack, wanted: Sequence[str | Mapping[str, Any]] | None) -> list[Area]:
    """Areas from names / keys (any script) or stored area dicts; empty = the whole country ([])."""
    out: dict[str, Area] = {}
    for item in wanted or ():
        if isinstance(item, Mapping):
            if {"key", "en", "native", "latn"} <= set(item):
                area = Area.model_validate({k: v for k, v in item.items() if k in _AREA_FIELDS})
            else:
                area = area_from_text(pack, str(item.get("key") or item.get("en") or ""))[0]
        else:
            area = area_from_text(pack, str(item))[0]
        out.setdefault(area.key, area)
    return list(out.values())


def _condition_path(lexicon_dir: Path, key: str | None) -> tuple[Path, list[str]]:
    warnings: list[str] = []
    if key:
        path = lexicon_dir / "conditions" / f"{key}.yaml"
        if path.exists():
            return path, warnings
        warnings.append(f"condition lexicon {key!r} not found; using the {DEFAULT_CONDITION_KEY!r} seed")
    return lexicon_dir / "conditions" / f"{DEFAULT_CONDITION_KEY}.yaml", warnings


def merge_extra_terms(compiled: CompiledCondition, extra: ExtraTerms | None) -> tuple[CompiledCondition, int]:
    """Add LLM terms (normalised like the seed terms) that the compiled lexicon does not have yet."""
    if extra is None:
        return compiled, 0
    have = {(t.key, t.kind) for t in compiled.terms}
    added: list[CompiledTerm] = []
    for kind in ("aud", "act", "strong", "neg"):
        for raw in getattr(extra, kind):
            text, whole = parse_term(raw)
            if not text:
                continue
            try:
                keys = condition_term_keys(text)
            except ValueError:
                continue
            for key in keys:
                if (key, kind) in have or not key:
                    continue
                have.add((key, kind))
                added.append(
                    CompiledTerm(
                        key=key, term=text, kind=kind, whole_word=whole or len(key) < 4, group=EXTRA_GROUP
                    )
                )
    if not added:
        return compiled, 0
    groups = (*compiled.groups, EXTRA_GROUP)
    merged = compiled.model_copy(update={"terms": (*compiled.terms, *added), "groups": groups})
    return merged.model_copy(update={"fingerprint": f"{compiled.fingerprint}+x{len(added)}"}), len(added)


def lexicon_block(
    lexicon_dir: Path, condition_key: str | None, country: str, extra: ExtraTerms | None = None
) -> tuple[dict[str, Any], list[str]]:
    path, warnings = _condition_path(lexicon_dir, condition_key)
    condition = _load("condition", path)
    compiled = compile_condition(condition, country=country)
    compiled, n_extra = merge_extra_terms(compiled, extra)
    preview: dict[str, list[str]] = {k: [] for k in ("aud", "act", "strong", "neg")}
    for t in compiled.terms:
        bucket = preview.get(t.kind)
        if bucket is not None and len(bucket) < PREVIEW_TERMS and t.term not in bucket:
            bucket.append(t.term)
    block = {
        "key": condition.key,
        "version": condition.version,
        "description": condition.description,
        "window_tokens": condition.window_tokens,
        "groups": list(compiled.groups),
        "terms": preview,
        "term_count": len(compiled.terms),
        "fingerprint": compiled.fingerprint,
        "source": f"lexicons/conditions/{path.name}",
        "extra_terms": extra.model_dump()
        if extra is not None
        else {k: [] for k in ("aud", "act", "strong", "neg")},
        "extra_term_count": n_extra,
        "compiled": compiled.model_dump(mode="json"),
    }
    return block, warnings


def matcher_from_spec(spec: Mapping[str, Any]) -> ConditionMatcher:
    """The S6 prefilter matcher exactly as compiled into a spec (seed + extra terms)."""
    return ConditionMatcher(CompiledCondition.model_validate(spec["lexicon"]["compiled"]))


def icp_block(pack: CountryPack, icp_keys: Sequence[str], lexicon_dir: Path) -> dict[str, Any]:
    icp_map = _load("icp", lexicon_dir / "icp_nace.yaml")
    out: dict[str, Any] = {}
    for key in icp_keys:
        entry = icp_map.icps.get(key)
        if entry is None:
            raise ValueError(f"unknown ICP {key!r}; have {sorted(icp_map.icps)}")
        tags = pack.maps_search_terms.get(key, {})
        main_first = sorted(tags, key=lambda t: t.split("-", 1)[0] != pack.main_language)
        out[key] = {
            "label": entry.label,
            "icp_class": entry.icp_class,
            "nace": list(entry.nace),
            "national_codes": entry.activity_codes(pack.code),
            "osm_tags": list(entry.osm_tags),
            "dataforseo_categories": list(entry.dataforseo_categories),
            "overture_categories": list(entry.overture_categories),
            "name_terms": list(entry.name_terms),
            "registry_selectors": [s.key for s in pack.sources_for(key)],
            "maps_search_terms": {t: list(tags[t]) for t in main_first},
            "maps_terms": list(dict.fromkeys(term for t in main_first for term in tags[t])),
            "channel_order": pack.channel_order(key, entry.icp_class),
            "channel_mode": pack.channel_mode(key, entry.icp_class),
        }
    return out


def persona_block(
    country: str, persona_keys: Sequence[str], lexicon_dir: Path, *, tiers: Sequence[str] = ("T1", "T2")
) -> tuple[dict[str, Any], list[str]]:
    """Titles of the campaign personas (default: every T1/T2 persona of the country)."""
    pack = _load("personas", lexicon_dir / "personas.yaml").countries.get(country.upper())
    if pack is None:
        return {}, [f"no persona pack for {country}"]
    wanted = list(persona_keys) or [k for k, p in pack.personas.items() if p.tier in tiers]
    out: dict[str, Any] = {}
    warnings: list[str] = []
    for key in wanted:
        persona = pack.personas.get(key)
        if persona is None:
            warnings.append(f"persona {key!r} is not defined for {country} (lexicons/personas.yaml)")
            continue
        out[key] = {
            "label": persona.description or key.replace("_", " ").capitalize(),
            "tier": persona.tier,
            "titles": list(persona.titles),
        }
    return out, warnings


def rubric_block(
    condition_text: str, recency_months: int, rubric_lexicon: Mapping[str, Any]
) -> dict[str, Any]:
    yes = [
        "A verbatim quote from the org's own website or social profile showing it runs or hosts "
        f"the activity "
        f"('{condition_text}') itself",
        f"Dated evidence (event date or post date) within the last {recency_months} months",
    ]
    no = [
        "At least 6 months of dated coverage (site news / posts) without any such activity",
        "Or the org clearly is not this kind of business (wrong category, closed)",
    ]
    uncertain = [
        "Activity is mentioned but undated or older than the recency window",
        "Evidence is only third-party (reviews, directories, tickets sold by others)",
        "Less than 6 months of dated coverage and no qualifying activity",
    ]
    text = (
        f"Condition: {condition_text}\n"
        f"Answer yes | no | uncertain | no_signal with a confidence 0..1.\n"
        f"YES requires: {'; '.join(yes)}.\nNO requires: {'; '.join(no)}.\n"
        f"UNCERTAIN when: {'; '.join(uncertain)}.\n"
        "NO_SIGNAL when the texts contain nothing about activities at all.\n"
        "Quote evidence verbatim in the original language (quotes are verified against the source) and add "
        "an English gloss. Lexicon hint: "
        f"{rubric_lexicon.get('description', '').strip()}"
    )
    return {
        "condition_text": condition_text,
        "recency_months": recency_months,
        "yes_requires": yes,
        "no_requires": no,
        "uncertain_when": uncertain,
        "examples": [],
        "text": text,
    }


def feasibility_block(
    *,
    pack: CountryPack,
    areas: Sequence[Area],
    known: Sequence[bool],
    icp_keys: Sequence[str],
    max_places: int | None,
    max_places_total: int | None,
    max_cost_usd: float | None,
    lead_target: int,
    language: str,
    warnings: list[str],
) -> dict[str, Any]:
    runs = max(len(areas), 1) * max(len(icp_keys), 1)
    per_run = max_places or MAX_PLACES_CEILING
    planned = min(runs * per_run, max_places_total or runs * per_run)
    low = round(min(planned, runs * 60) * EST_DISCOVERY_USD_PER_PLACE + runs * 0.002, 4)
    high = round(planned * EST_DISCOVERY_USD_PER_PLACE + runs * 0.002, 4)
    if max_cost_usd is not None:
        low, high = min(low, max_cost_usd), min(high, max_cost_usd)
    if not areas:
        warnings.append(f"no areas: S1 sweeps the whole country ({pack.name.en})")
    unknown = [a.native for a, k in zip(areas, known, strict=True) if not k]
    if unknown:
        warnings.append(f"areas not in the {pack.code} pack (searched by name as typed): {unknown}")
    if planned < lead_target:
        warnings.append(f"at most {planned} places are planned, below the lead target {lead_target}")
    chosen = {a.key for a in areas}
    return {
        "universe_size": 0,  # unknown until S1 runs (bizhack.discovery)
        "by_icp": [{"icp_key": k, "count": 0} for k in icp_keys],
        "with_website_share": 0,
        "est_qualified_rate": {"low": 0, "high": 0},
        "est_max_leads": {"low": 0, "high": planned},
        "est_cost_usd": {"low": low, "high": high},
        "est_cost_per_lead_usd": {"low": 0, "high": 0},
        "lead_target_feasible": planned >= lead_target,
        "warnings": ["universe not sized yet: estimates cover S1 discovery only", *warnings],
        "expansions": [a.en for a in pack.areas if a.key not in chosen][:5],
        "discovery": {
            "country": pack.code,
            "areas": [{**a.model_dump(), "known": k} for a, k in zip(areas, known, strict=True)],
            "icp_keys": list(icp_keys),
            "max_places": max_places,
            "max_places_total": max_places_total,
            "max_cost_usd": max_cost_usd,
            "language": language,
            "include_contacts": True,
            "est_cost_usd": high,
        },
    }


def build_campaign_spec(
    campaign: Mapping[str, Any],
    *,
    areas: Sequence[str | Mapping[str, Any]] | None = None,
    max_places: int | None = None,
    extra_terms: ExtraTerms | None = None,
    lexicon_dir: str | Path | None = None,
    compiled_by: str | None = None,
) -> dict[str, Any]:
    """Pure compile: campaign row (dict) -> spec dict (not persisted; see compile_campaign_spec)."""
    from bizhack.discovery.candidate import DEFAULT_PRIOR_WEIGHTS  # discovery imports this module

    lex = Path(lexicon_dir) if lexicon_dir is not None else default_lexicon_dir()
    country = str(campaign["country"]).upper()
    pack = get_pack(country)
    icp_keys = list(dict.fromkeys(campaign.get("icp_keys") or []))
    if not icp_keys:
        raise ValueError("campaign has no icp_keys")
    wanted = areas if areas is not None else _campaign_value(campaign, "areas")
    area_list: list[Area] = []
    known: list[bool] = []
    for item in wanted or ():
        area, is_known = (
            (resolve_areas(pack, [item])[0], True)
            if isinstance(item, Mapping)
            else area_from_text(pack, str(item))
        )
        if area.key not in {a.key for a in area_list}:
            area_list.append(area)
            known.append(is_known)
    places = max_places if max_places is not None else _campaign_value(campaign, "max_places")
    if places is not None and int(places) < 1:
        raise ValueError("max_places must be >= 1")
    total = _campaign_value(campaign, "max_places_total")
    cost_cap = _campaign_value(campaign, "discovery_budget_usd")
    if cost_cap is None and campaign.get("budget_usd") is not None:
        cost_cap = round(float(campaign["budget_usd"]) * DISCOVERY_BUDGET_SHARE, 4)
    personas = [p if isinstance(p, str) else str(p.get("key")) for p in campaign.get("personas") or []]
    lexicon, warnings = lexicon_block(lex, campaign.get("condition_key"), country, extra_terms)
    persona_map, persona_warnings = persona_block(country, personas, lex)
    language = maps_language(pack)
    spec = {
        "campaign_id": str(campaign["id"]) if campaign.get("id") else None,
        "country": country,
        "icp_mapping": icp_block(pack, icp_keys, lex),
        "lexicon": lexicon,
        "rubric": rubric_block(
            str(campaign.get("condition_text") or lexicon["description"]),
            int(campaign.get("recency_months") or 12),
            lexicon,
        ),
        "persona_map": persona_map,
        "prior_weights": dict(DEFAULT_PRIOR_WEIGHTS),
        "signal_queries": [],
        "feasibility": feasibility_block(
            pack=pack,
            areas=area_list,
            known=known,
            icp_keys=icp_keys,
            max_places=int(places) if places is not None else None,
            max_places_total=int(total) if total is not None else None,
            max_cost_usd=float(cost_cap) if cost_cap is not None else None,
            lead_target=int(campaign.get("lead_target") or 1),
            language=language,
            warnings=warnings + persona_warnings,
        ),
        "compiled_by": compiled_by or f"{COMPILER} (templates)",
    }
    spec["areas"] = spec["feasibility"]["discovery"]["areas"]
    return spec


def discovery_plan(spec: Mapping[str, Any]) -> Mapping[str, Any]:
    """The S1 plan stored in a spec (feasibility.discovery), or {}."""
    feas = spec.get("feasibility")
    plan = feas.get("discovery") if isinstance(feas, Mapping) else None
    return plan if isinstance(plan, Mapping) else {}


def as_uuid(value: UUID | str) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))
