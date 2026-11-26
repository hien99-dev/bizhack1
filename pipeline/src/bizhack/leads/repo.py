"""Leads repository (S11): lead rows (unique campaign/org/person) and the CSV export query."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from bizhack.crawl.state import fetch_all, fetch_one

from .logic import ContactRow, LeadPick, PersonRow

EXPORT_COLUMNS: tuple[str, ...] = (
    "org", "org_latn", "city", "website", "instagram", "person", "role", "persona", "email", "email_class",
    "tier", "phone", "verdict", "confidence", "top_quote_orig", "quote_en", "evidence_url", "campaign",
    # extras (after the agreed columns)
    "email_verify_status", "email_provenance", "email_source_url", "person_source_url", "lead_id", "org_id",
)  # fmt: skip


async def load_inputs(
    conn: AsyncConnection[Any], campaign_id: UUID, org_id: UUID
) -> tuple[list[PersonRow], list[ContactRow], float | None]:
    persons = [
        PersonRow(**r)
        for r in await fetch_all(
            conn,
            "select id, full_name, persona_key, role_tier from person where org_id = %s and not stale_flag",
            (org_id,),
        )
    ]
    contacts = [
        ContactRow(**r)
        for r in await fetch_all(
            conn,
            "select id, channel, value, person_id, email_class, provenance, verify_status from contact_point "
            "where org_id = %s and coalesce(verify_status, '') not in ('invalid', 'disposable') "
            "order by created_at",
            (org_id,),
        )
    ]
    row = await fetch_one(
        conn,
        "select v.confidence from campaign_org co join verdict v on v.id = co.verdict_id "
        "where co.campaign_id = %s and co.org_id = %s",
        (campaign_id, org_id),
    )
    return persons, contacts, (row["confidence"] if row else None)


async def suppressed(conn: AsyncConnection[Any], org_id: UUID, values: Sequence[str]) -> bool:
    """True when the org or one of its contact values is on the suppression list (sha256 hex)."""
    row = await fetch_one(
        conn,
        """
        select exists (
          select 1 from suppression s
          where (s.kind = 'org'
                 and s.value_hash = encode(sha256(convert_to(%(org)s::text, 'UTF8')), 'hex'))
             or (s.kind in ('email', 'phone', 'domain')
                 and s.value_hash = any (
                   select encode(sha256(convert_to(lower(v), 'UTF8')), 'hex')
                   from unnest(%(values)s::text[]) v))
        ) as hit
        """,
        {"org": str(org_id), "values": list(values)},
    )
    return bool(row and row["hit"])


async def save_leads(
    conn: AsyncConnection[Any],
    campaign_id: UUID,
    org_id: UUID,
    picks: Sequence[LeadPick],
    *,
    counted_fn: Any,
    status: str = "ready",
    counted_flags: Sequence[bool] | None = None,
) -> list[UUID]:
    """Upsert the picked leads; 'ready' leads of the org that were not picked again are removed.

    ``counted_flags`` (one per pick) overrides ``counted_fn(tier)``, e.g. lead_unit 'org' counts
    only the org's best lead toward the target."""
    ids: list[UUID] = []
    for i, p in enumerate(picks):
        is_counted = counted_flags[i] if counted_flags is not None else counted_fn(p.tier)
        cur = await conn.execute(
            """
            insert into lead (campaign_id, org_id, person_id, best_contact_id, tier, persona_key, score,
                              counted, count_reason, status)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (campaign_id, org_id, person_id) do update set
              best_contact_id = excluded.best_contact_id, tier = excluded.tier,
              persona_key = excluded.persona_key,
              score = excluded.score, counted = excluded.counted, count_reason = excluded.count_reason,
              status = case when lead.status in ('ready', 'suppressed') then excluded.status
                            else lead.status end
            returning id
            """,
            (
                campaign_id,
                org_id,
                p.person_id,
                p.contact_id,
                p.tier,
                p.persona_key,
                p.score,
                bool(is_counted) and status == "ready",
                None if status == "ready" else status,
                status,
            ),  # fmt: skip
        )
        row = await cur.fetchone()
        assert row is not None
        ids.append(row[0])
    await conn.execute(
        "delete from lead where campaign_id = %s and org_id = %s and status = 'ready' "
        "and not (id = any(%s::uuid[]))",
        (campaign_id, org_id, ids),
    )
    return ids


_EXPORT_SQL = """
select
  l.id as lead_id, o.id as org_id, o.name_orig as org, o.name_latn as org_latn, o.city,
  o.website_url as website,
  ig.url as instagram,
  p.full_name as person, p.role_raw as role, coalesce(p.persona_key, l.persona_key) as persona,
  em.value as email, em.email_class, em.verify_status as email_verify_status,
  em.provenance as email_provenance,
  em.source_url as email_source_url,
  l.tier, ph.value as phone,
  v.verdict, v.confidence,
  ev.quote_orig as top_quote_orig, ev.quote_en, ev.url as evidence_url,
  c.name as campaign, p.source_url as person_source_url
from lead l
join campaign c on c.id = l.campaign_id
join org o on o.id = l.org_id
left join person p on p.id = l.person_id
left join campaign_org co on co.campaign_id = l.campaign_id and co.org_id = l.org_id
left join verdict v on v.id = co.verdict_id
left join contact_point best on best.id = l.best_contact_id
left join lateral (
  select cp.value, cp.email_class, cp.verify_status, cp.provenance, cp.source_url
  from contact_point cp
  where cp.org_id = l.org_id and cp.channel = 'email'
    and (cp.person_id is null or cp.person_id is not distinct from l.person_id)
    and coalesce(cp.verify_status, '') not in ('invalid', 'disposable')
  order by (cp.id = best.id) desc, (cp.person_id is not null) desc,
           array_position(array['A1', 'A2', 'B1', 'B2', 'C', 'D'], cp.tier) nulls last, cp.created_at
  limit 1
) em on true
left join lateral (
  select cp.value from contact_point cp
  where cp.org_id = l.org_id and cp.channel = 'phone'
    and (cp.person_id is null or cp.person_id is not distinct from l.person_id)
  order by (cp.person_id is not null) desc, cp.created_at
  limit 1
) ph on true
left join lateral (
  select sp.url, sp.handle from social_profile sp
  where sp.org_id = l.org_id and sp.platform = 'instagram'
  order by sp.match_score desc nulls last, sp.created_at
  limit 1
) ig on true
left join lateral (
  select e.quote_orig, e.quote_en, e.url from evidence e
  where e.verdict_id = v.id
  order by e.verified desc, e.rank, e.event_date desc nulls last
  limit 1
) ev on true
where l.campaign_id = %(campaign)s and l.status <> 'suppressed'
  and (%(min_rank)s::int is null
       or array_position(array['A1', 'A2', 'B1', 'B2', 'C', 'D'], l.tier) <= %(min_rank)s::int)
order by array_position(array['A1', 'A2', 'B1', 'B2', 'C', 'D'], l.tier), l.score desc nulls last, o.name_orig
"""


async def export_rows(
    conn: AsyncConnection[Any], campaign_id: UUID, *, min_tier: str | None = None
) -> list[dict[str, Any]]:
    min_rank = ("A1", "A2", "B1", "B2", "C", "D").index(min_tier) + 1 if min_tier else None
    return await fetch_all(conn, _EXPORT_SQL, {"campaign": campaign_id, "min_rank": min_rank})


async def mark_exported(conn: AsyncConnection[Any], lead_ids: Sequence[UUID]) -> None:
    await conn.execute(
        "update lead set status = 'exported', exported_at = now() "
        "where id = any(%s::uuid[]) and status = 'ready'",
        (list(lead_ids),),
    )
