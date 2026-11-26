"""People repository (S9): person rows (unique per org + name_key) and person-published emails."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from bizhack.qualify.bundle import Source
from bizhack.qualify.repo import social_sources

from .extract import PersonCandidate


async def load_social_bios(conn: AsyncConnection[Any], org_id: UUID) -> list[Source]:
    """Bios of the org's Instagram profiles that passed S8's link-graph check."""
    return await social_sources(conn, org_id, kinds=("bio",))


async def upsert_person(
    conn: AsyncConnection[Any], org_id: UUID, campaign_id: UUID | None, cand: PersonCandidate
) -> UUID:
    snapshot = hashlib.sha256((cand.quote or cand.full_name).encode("utf-8")).hexdigest()
    cur = await conn.execute(
        """
        insert into person (org_id, campaign_id, full_name, name_latn, name_key, name_keys, role_raw,
                            role_norm, persona_key, role_tier, source_type, source_url, snapshot_sha256,
                            last_confirmed)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
        on conflict (org_id, name_key) do update set
          name_keys = array(select distinct k from unnest(person.name_keys || excluded.name_keys) k),
          role_raw = coalesce(excluded.role_raw, person.role_raw),
          role_norm = case when excluded.persona_key is not null then excluded.role_norm
                           else person.role_norm end,
          persona_key = coalesce(excluded.persona_key, person.persona_key),
          role_tier = case
            when excluded.role_tier is null then person.role_tier
            when person.role_tier is null or excluded.role_tier < person.role_tier then excluded.role_tier
            else person.role_tier end,
          source_url = coalesce(person.source_url, excluded.source_url),
          campaign_id = coalesce(person.campaign_id, excluded.campaign_id),
          snapshot_sha256 = excluded.snapshot_sha256,
          last_confirmed = now(),
          stale_flag = false
        returning id
        """,
        (
            org_id,
            campaign_id,
            cand.full_name,
            cand.name_latn,
            cand.name_key,
            list(cand.name_keys),
            cand.role_raw,
            cand.role_norm,
            cand.persona_key,
            cand.role_tier,
            cand.source_type,
            cand.source_url,
            snapshot,
        ),  # fmt: skip
    )
    row = await cur.fetchone()
    assert row is not None
    person_id: UUID = row[0]
    if cand.email:
        provenance = "org_social" if cand.source_type == "org_social" else "org_published"
        await conn.execute(
            """
            insert into contact_point (org_id, person_id, channel, value, value_norm, provenance, source_url,
                                       excerpt)
            values (%s, %s, 'email', %s, %s, %s, %s, %s)
            on conflict (org_id, channel, value_norm, person_id) do update set
              source_url = coalesce(contact_point.source_url, excluded.source_url),
              excerpt = coalesce(contact_point.excerpt, excluded.excerpt), observed_at = now()
            """,
            (org_id, person_id, cand.email, cand.email.lower(), provenance, cand.source_url, cand.quote),
        )
    return person_id
