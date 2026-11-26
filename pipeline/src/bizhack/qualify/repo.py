"""Qualify repository (S6/S7): condition rows, org context + sources in, verdict/evidence out."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from bizhack.crawl.extract import JsonLdEvent
from bizhack.crawl.repo import load_org_pages
from bizhack.crawl.state import Campaign, fetch_all, fetch_one
from bizhack.crawl.store import BlobStore, get_text
from bizhack.lexicon import (
    CompiledCondition,
    Condition,
    compile_condition,
    default_lexicon_dir,
    load_condition,
    load_icp_map,
)
from bizhack.social import get_social_text

from .bundle import OrgContext, Source, events_source
from .decide import Decision

DEFAULT_CONDITION = "kids_family_events"
EXTRA_GROUP = "campaign_extra"
MAX_SOCIAL_POSTS = 12


def _yaml_condition(name: str | None) -> Condition | None:
    if not name:
        return None
    path = default_lexicon_dir() / "conditions" / f"{name}.yaml"
    return load_condition(path) if path.exists() else None


def compiled_condition(campaign: Campaign) -> CompiledCondition:
    """The campaign's S6 prefilter lexicon, compiled for its country.

    Preference: campaign_spec.lexicon.compiled (S0 compile output: seed + extra terms, exactly as
    reviewed), else a full condition in the spec (``groups``), else the YAML named by
    spec ``condition``/``key``/``base`` or campaign.condition_key, else kids_family_events; spec
    ``extra_terms`` {aud, act, strong, neg, weak_only} then become one more group.
    """
    spec = campaign.spec_lexicon or {}
    if isinstance(spec.get("compiled"), dict):
        return CompiledCondition.model_validate(spec["compiled"])
    if isinstance(spec.get("groups"), dict) and "description" in spec:
        cond = Condition.model_validate({k: v for k, v in spec.items() if k in Condition.model_fields})
    else:
        names = [spec.get("condition"), spec.get("key"), spec.get("base"), campaign.condition_key]
        cond = next((c for c in map(_yaml_condition, names) if c is not None), None)
        cond = cond or load_condition(default_lexicon_dir() / "conditions" / f"{DEFAULT_CONDITION}.yaml")
    groups = list(cond.country_groups.get(campaign.country.upper()) or cond.groups)
    extra = spec.get("extra_terms") or spec.get("extra")
    if isinstance(extra, dict) and any(extra.get(k) for k in ("aud", "act", "strong", "neg", "weak_only")):
        data = cond.model_dump()
        data["groups"][EXTRA_GROUP] = {
            "description": "campaign-specific terms",
            **{k: list(extra.get(k) or []) for k in ("aud", "act", "strong", "neg", "weak_only")},
        }
        cond = Condition.model_validate(data)
        groups.append(EXTRA_GROUP)
    return compile_condition(cond, groups=groups)


def condition_key_for(campaign: Campaign, compiled: CompiledCondition) -> str:
    """Verdict reuse key: '<lexicon key>_<sha1(normalised condition text)[:10]>'. Verdicts are only
    reused for the exact same condition text (PLAN: reuse on an exact condition hash)."""
    digest = hashlib.sha1(" ".join(campaign.condition_text.lower().split()).encode()).hexdigest()[:10]
    return f"{compiled.key}_{digest}"


async def ensure_condition(
    conn: AsyncConnection[Any], campaign: Campaign, compiled: CompiledCondition, key: str
) -> None:
    """The condition row verdict.condition_key references (campaign.condition_key is left alone)."""
    await conn.execute(
        "insert into condition (condition_key, text, version, lexicon) values (%s, %s, %s, %s) "
        "on conflict (condition_key) do nothing",
        (
            key,
            campaign.condition_text,
            compiled.version,
            Jsonb({"key": compiled.key, "version": compiled.version, "fingerprint": compiled.fingerprint}),
        ),  # fmt: skip
    )


def icp_label(icp: str | None) -> str | None:
    if not icp:
        return None
    try:
        entry = load_icp_map(default_lexicon_dir() / "icp_nace.yaml").icps.get(icp)
    except (OSError, ValueError):
        return None
    return entry.label if entry else None


async def load_org_context(conn: AsyncConnection[Any], campaign: Campaign, org_id: UUID) -> OrgContext:
    row = await fetch_one(
        conn,
        """
        select o.id, o.name_orig, o.name_latn, o.country, o.city, o.website_url, o.icp_types,
               exists (select 1 from social_profile sp where sp.org_id = o.id
                       and sp.platform in ('instagram', 'facebook')) as has_social,
               (select coalesce(sr.payload ->> 'category', sr.payload ->> 'categoryName',
                                sr.payload -> 'categories' ->> 0)
                  from source_record sr where sr.org_id = o.id
                  order by sr.fetched_at desc limit 1) as category
        from org o where o.id = %s
        """,
        (org_id,),
    )
    if row is None:
        raise LookupError(f"org {org_id} not found")
    icp = next((t for t in row["icp_types"] or [] if t in campaign.icp_keys), None)
    icp = icp or (campaign.icp_keys[0] if len(campaign.icp_keys) == 1 else None)
    return OrgContext(
        org_id=org_id,
        name=row["name_orig"],
        name_latn=row["name_latn"],
        country=row["country"],
        icp=icp,
        icp_label=icp_label(icp) or (", ".join(campaign.icp_keys) if icp is None else None),
        category=row["category"],
        city=row["city"],
        website=row["website_url"],
        has_social=bool(row["has_social"]),
    )


async def load_sources(
    conn: AsyncConnection[Any], store: BlobStore, org_id: UUID, *, include_social: bool = True
) -> list[Source]:
    """Page texts (+ their JSON-LD events), registry texts and accepted social bios/captions."""
    sources: list[Source] = []
    for page in await load_org_pages(conn, org_id):
        text = await get_text(store, page.storage_key)
        if text and text.strip():
            sources.append(Source(url=page.url, text=text, channel="web", kind=page.kind, page_id=page.id))
        events = []
        for raw in page.jsonld_events:
            try:
                events.append(JsonLdEvent.model_validate(raw))
            except ValueError:
                continue
        if ev := events_source(page.url, events, page.id):
            sources.append(ev)
    for row in await fetch_all(
        conn, "select kind, text from org_text where org_id = %s order by created_at", (org_id,)
    ):
        sources.append(
            Source(url=f"registry:{row['kind']}", text=row["text"], channel="registry", kind="about")
        )
    if include_social:
        sources += await social_sources(conn, org_id)
    return sources


async def social_sources(
    conn: AsyncConnection[Any], org_id: UUID, *, kinds: tuple[str, ...] = ("bio", "post")
) -> list[Source]:
    """Bio + latest captions of the org's Instagram profiles that passed S8's link-graph check
    (bizhack.social.get_social_text), as verbatim sources."""
    social = await get_social_text(org_id, conn, max_posts=MAX_SOCIAL_POSTS)
    return [
        Source(
            url=b.url,
            text=b.text,
            channel="ig" if b.platform == "instagram" else "fb",
            kind="ig",
            posted=b.posted_at.date() if b.posted_at else None,
        )  # fmt: skip
        for b in social.blocks
        if b.kind in kinds and b.text.strip()
    ]


async def find_verdict(
    conn: AsyncConnection[Any], org_id: UUID, condition_key: str, evidence_hash: str, prompt_version: str
) -> dict[str, Any] | None:
    return await fetch_one(
        conn,
        "select id, verdict, confidence from verdict where org_id = %s and condition_key = %s "
        "and evidence_hash = %s and prompt_version = %s",
        (org_id, condition_key, evidence_hash, prompt_version),
    )


async def save_verdict(
    conn: AsyncConnection[Any],
    org_id: UUID,
    condition_key: str,
    evidence_hash: str,
    prompt_version: str,
    decision: Decision,
    *,
    model_id: str | None = None,
    escalated: bool = False,
    cost_usd: float = 0.0,
) -> UUID:
    cur = await conn.execute(
        """
        insert into verdict (org_id, condition_key, evidence_hash, prompt_version, model_id, verdict,
                             evidence_tier, confidence, audience, event_types, last_event_date, rationale,
                             escalated, cost_usd)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (org_id, condition_key, evidence_hash, prompt_version) do update set
          model_id = excluded.model_id, verdict = excluded.verdict, evidence_tier = excluded.evidence_tier,
          confidence = excluded.confidence, audience = excluded.audience, event_types = excluded.event_types,
          last_event_date = excluded.last_event_date, rationale = excluded.rationale,
          escalated = excluded.escalated, cost_usd = excluded.cost_usd
        returning id
        """,
        (
            org_id,
            condition_key,
            evidence_hash,
            prompt_version,
            model_id,
            decision.verdict,
            decision.evidence_tier,
            decision.confidence,
            list(decision.audience),
            list(decision.event_types),
            decision.last_event_date,
            decision.rationale or None,
            escalated,
            round(cost_usd, 6),
        ),  # fmt: skip
    )
    row = await cur.fetchone()
    assert row is not None
    verdict_id: UUID = row[0]
    await conn.execute("delete from evidence where verdict_id = %s", (verdict_id,))
    for rank, ev in enumerate(decision.evidence):
        await conn.execute(
            """
            insert into evidence (verdict_id, channel, url, quote_orig, quote_en, event_date, verified,
                                  rank, page_id)
            values (%s, %s, %s, %s, %s, %s, true, %s, %s)
            on conflict (verdict_id, url, quote_hash) do nothing
            """,
            (verdict_id, ev.channel, ev.url, ev.quote_orig, ev.quote_en, ev.event_date, rank, ev.page_id),
        )
    return verdict_id
