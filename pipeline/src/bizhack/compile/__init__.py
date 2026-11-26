"""S0-lite campaign compile (templates from the repo YAML; optional LLM extra terms, off by default).

Usage::

    from bizhack.compile import compile_campaign_spec
    spec = await compile_campaign_spec(campaign_id, pool)            # persists campaign_spec v n+1
    spec = await compile_campaign_spec(campaign_id, pool, areas=["Novi Sad", "Beograd"], max_places=100)
    spec["icp_mapping"]["play_centre"]["maps_terms"]   # ['играоница', 'рођендаоница', 'igraonica', ...]
    spec["feasibility"]["discovery"]["areas"]          # S1 plan read by bizhack.discovery.run_discovery
    matcher_from_spec(spec).match(text).band           # S6 prefilter built from the spec
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from psycopg.types.json import Jsonb

from bizhack.compile.spec import (
    COMPILER,
    DEFAULT_CONDITION_KEY,
    DISCOVERY_BUDGET_SHARE,
    MAX_PLACES_CEILING,
    ExtraTerms,
    area_from_text,
    as_uuid,
    build_campaign_spec,
    discovery_plan,
    maps_language,
    matcher_from_spec,
    merge_extra_terms,
    resolve_areas,
)
from bizhack.gateway.pgconn import AsyncDB, connection

__all__ = [
    "COMPILER",
    "DEFAULT_CONDITION_KEY",
    "DISCOVERY_BUDGET_SHARE",
    "MAX_PLACES_CEILING",
    "ExtraTerms",
    "area_from_text",
    "build_campaign_spec",
    "compile_campaign_spec",
    "discovery_plan",
    "load_campaign",
    "maps_language",
    "matcher_from_spec",
    "merge_extra_terms",
    "persist_spec",
    "resolve_areas",
    "suggest_extra_terms",
]

log = structlog.get_logger("bizhack.compile")

SPEC_COLUMNS = (
    "icp_mapping", "lexicon", "rubric", "persona_map", "prior_weights", "signal_queries", "feasibility",
)  # fmt: skip


async def load_campaign(db: AsyncDB, campaign_id: UUID | str) -> dict[str, Any]:
    async with connection(db) as conn:
        cur = await conn.execute("select to_jsonb(c) from campaign c where c.id = %s", [as_uuid(campaign_id)])
        row = await cur.fetchone()
    if row is None:
        raise LookupError(f"campaign {campaign_id} not found")
    return dict(row[0])


async def persist_spec(db: AsyncDB, campaign_id: UUID | str, spec: Mapping[str, Any]) -> tuple[UUID, int]:
    """Insert campaign_spec version n+1 and point campaign.current_spec_version at it."""
    cid = as_uuid(campaign_id)
    async with connection(db) as conn:
        await conn.execute("select id from campaign where id = %s for update", [cid])
        cur = await conn.execute(
            f"""
            insert into campaign_spec (campaign_id, version, {", ".join(SPEC_COLUMNS)}, compiled_by)
            values (%s, (select coalesce(max(version), 0) + 1 from campaign_spec where campaign_id = %s),
                    {", ".join(["%s"] * len(SPEC_COLUMNS))}, %s)
            returning id, version
            """,
            [cid, cid, *(Jsonb(spec[c]) for c in SPEC_COLUMNS), spec.get("compiled_by")],
        )
        row = await cur.fetchone()
        assert row is not None
        await conn.execute("update campaign set current_spec_version = %s where id = %s", [row[1], cid])
    return row[0], row[1]


async def suggest_extra_terms(
    gateway: Any, campaign: Mapping[str, Any], spec: Mapping[str, Any]
) -> ExtraTerms:
    """Ask the `compile` LLM route for extra local-language prefilter terms (costs a ledger row)."""
    from bizhack.gateway import CallContext, Capability
    from bizhack.gateway.adapters.openrouter import LLMRequest

    lex = spec["lexicon"]
    prompt = (
        f"Country: {spec['country']}. ICPs: {', '.join(spec['icp_mapping'])}.\n"
        f"Condition: {campaign.get('condition_text') or lex['description']}\n"
        f"Existing audience terms: {', '.join(lex['terms']['aud'])}\n"
        f"Existing activity terms: {', '.join(lex['terms']['act'])}\n"
        f"Existing strong phrases: {', '.join(lex['terms']['strong'])}\n"
        "Suggest up to 20 additional words or short phrases per role, in the local language(s) and the "
        "scripts locals use (Cyrillic and Latin where both are used), that websites or Instagram posts of "
        "these orgs use when they run such activities: aud = audience words, act = activity / event words, "
        "strong = phrases that alone show the activity, neg = look-alikes that must NOT count. "
        "Only real local usage; no translations of English marketing terms."
    )
    request = LLMRequest(
        messages=[
            {
                "role": "system",
                "content": "You build multilingual keyword lexicons for Balkan lead research.",
            },
            {"role": "user", "content": prompt},
        ],
        schema_model=ExtraTerms,
        max_tokens=1500,
    )
    cid = campaign.get("id")
    ctx = CallContext(campaign_id=as_uuid(cid) if cid else None, stage="S0")
    result = await gateway.run(Capability.LLM, "compile", request, ctx)
    value = result.value
    return value if isinstance(value, ExtraTerms) else ExtraTerms.model_validate(value)


async def compile_campaign_spec(
    campaign: UUID | str | Mapping[str, Any],
    db: AsyncDB | None = None,
    *,
    areas: Sequence[str | Mapping[str, Any]] | None = None,
    max_places: int | None = None,
    gateway: Any = None,
    llm_extra_terms: bool = False,
    persist: bool = True,
    lexicon_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Compile a campaign into a spec dict and (with ``db`` and ``persist``) store it as version n+1.

    ``campaign`` is a campaign id (needs ``db``) or a campaign row dict. Areas: the ``areas``
    argument, else campaign.areas (free text, any script; names outside the pack's list are
    searched as typed), empty = the whole country. ``max_places``: the argument, else
    campaign.max_places = the cap per actor run (area x ICP), null = no cap (the discovery budget,
    40% of budget_usd unless levers.discovery_budget_usd, decides; levers.max_places_total caps
    the sum). ``llm_extra_terms=True`` with a ``gateway`` adds LLM-suggested lexicon terms via
    the ``compile`` LLM route; a failure there is logged and the template spec is kept.
    The returned dict has ``spec_id`` and ``version`` when persisted.
    """
    if isinstance(campaign, Mapping):
        row = dict(campaign)
    else:
        if db is None:
            raise ValueError("a campaign id needs db to load the campaign")
        row = await load_campaign(db, campaign)
    spec = build_campaign_spec(row, areas=areas, max_places=max_places, lexicon_dir=lexicon_dir)
    if llm_extra_terms and gateway is not None:
        try:
            extra = await suggest_extra_terms(gateway, row, spec)
        except Exception as exc:  # LLM is optional: keep the template spec
            log.warning("compile.extra_terms_failed", error=type(exc).__name__, detail=str(exc)[:200])
        else:
            spec = build_campaign_spec(
                row,
                areas=areas,
                max_places=max_places,
                extra_terms=extra,
                lexicon_dir=lexicon_dir,
                compiled_by=f"{COMPILER} (templates + llm extra terms)",
            )
    if persist and db is not None and row.get("id"):
        spec_id, version = await persist_spec(db, row["id"], spec)
        spec = {**spec, "spec_id": str(spec_id), "version": version}
    return spec
