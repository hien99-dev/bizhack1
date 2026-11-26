"""Contacts repository (S10): observations in; contact_point rows and domain_fact (MX) out."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from bizhack.crawl.state import fetch_all, fetch_one
from bizhack.email.mx import MxInfo

from .logic import ContactDecision, Observation, PersonRef

MX_FRESH_DAYS = 30


async def load_org(conn: AsyncConnection[Any], org_id: UUID) -> dict[str, Any]:
    row = await fetch_one(
        conn,
        "select id, name_orig, country, site_key, website_url, phones_e164 from org where id = %s",
        (org_id,),
    )
    if row is None:
        raise LookupError(f"org {org_id} not found")
    return row


async def load_persons(conn: AsyncConnection[Any], org_id: UUID) -> list[PersonRef]:
    rows = await fetch_all(
        conn,
        "select id, full_name, role_tier, persona_key from person where org_id = %s and not stale_flag "
        "order by role_tier nulls last, full_name",
        (org_id,),
    )
    return [PersonRef(**r) for r in rows]


async def load_observations(conn: AsyncConnection[Any], org: dict[str, Any]) -> list[Observation]:
    """Stored contact_point rows first (S1/S8/S9 provenance kept), then org.phones_e164 (discovery
    listing: provenance vendor:maps), then crawled page signals; page phones are ordered by how
    many pages print them (footer numbers first)."""
    org_id = org["id"]
    obs: list[Observation] = []
    for r in await fetch_all(
        conn,
        "select channel, value, provenance, source_url, person_id, excerpt from contact_point "
        "where org_id = %s and channel in ('email', 'phone') order by person_id nulls last, created_at",
        (org_id,),
    ):
        obs.append(Observation(**r))
    for ph in org.get("phones_e164") or []:
        obs.append(Observation("phone", ph, "vendor:maps", org.get("website_url")))
    pages = await fetch_all(
        conn,
        """
        select distinct on (p.url_canonical) coalesce(p.final_url, p.url_canonical) as url, s.emails, s.phones
        from page p join page_signal s on s.page_id = p.id
        where p.org_id = %s
        order by p.url_canonical, p.fetched_at desc
        """,
        (org_id,),
    )
    for page in pages:
        for e in page["emails"] or []:
            obs.append(Observation("email", e, "org_published", page["url"]))
    counts = Counter(ph for page in pages for ph in set(page["phones"] or []))
    first_url = {ph: page["url"] for page in pages for ph in page["phones"] or []}
    for ph, _ in counts.most_common():
        obs.append(Observation("phone", ph, "org_published", first_url[ph]))
    return obs


async def domain_facts(conn: AsyncConnection[Any], domains: Sequence[str]) -> dict[str, bool]:
    """Fresh MX facts (checked within MX_FRESH_DAYS): domain -> has MX."""
    if not domains:
        return {}
    rows = await fetch_all(
        conn,
        "select domain, mx_hosts from domain_fact where domain = any(%s::text[]) and checked_at > %s",
        (list(domains), datetime.now(UTC) - timedelta(days=MX_FRESH_DAYS)),
    )
    return {r["domain"]: bool(r["mx_hosts"]) for r in rows}


async def save_domain_fact(conn: AsyncConnection[Any], info: MxInfo, *, is_freemail: bool) -> None:
    await conn.execute(
        """
        insert into domain_fact (domain, mx_hosts, mx_provider, is_freemail, checked_at)
        values (%s, %s, %s, %s, now())
        on conflict (domain) do update set
          mx_hosts = excluded.mx_hosts, mx_provider = excluded.mx_provider,
          is_freemail = excluded.is_freemail, checked_at = now()
        """,
        (info.domain.lower(), list(info.hosts), info.provider, is_freemail),
    )


async def apply_contacts(
    conn: AsyncConnection[Any], org_id: UUID, decisions: Sequence[ContactDecision]
) -> int:
    """Upsert one row per (channel, value): a person-linked decision takes over the org-level row."""
    existing = await fetch_all(
        conn, "select id, channel, value_norm, person_id from contact_point where org_id = %s", (org_id,)
    )
    by_value: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in existing:
        by_value.setdefault((row["channel"], row["value_norm"]), []).append(row)
    n = 0
    for d in decisions:
        rows = by_value.get((d.channel, d.value_norm), [])
        target = next((r for r in rows if r["person_id"] == d.person_id), None)
        if target is None and d.person_id is not None:
            target = next((r for r in rows if r["person_id"] is None), None)
        params = {
            "person": d.person_id, "value": d.value, "cls": d.email_class, "prov": d.provenance,
            "url": d.source_url, "excerpt": d.excerpt, "status": d.verify_status, "tier": d.tier,
        }  # fmt: skip
        if target is not None:
            await conn.execute(
                """
                update contact_point set person_id = %(person)s, value = %(value)s, email_class = %(cls)s,
                  provenance = %(prov)s, source_url = coalesce(source_url, %(url)s),
                  excerpt = coalesce(excerpt, %(excerpt)s), verify_status = %(status)s, tier = %(tier)s,
                  observed_at = now()
                where id = %(id)s
                """,
                {**params, "id": target["id"]},
            )
            if d.person_id is not None:  # drop a now-redundant org-level duplicate
                for r in rows:
                    if r["person_id"] is None and r["id"] != target["id"]:
                        await conn.execute("delete from contact_point where id = %s", (r["id"],))
        else:
            await conn.execute(
                """
                insert into contact_point (org_id, person_id, channel, value, value_norm, email_class,
                                           provenance, source_url, excerpt, verify_status, tier)
                values (%(org)s, %(person)s, %(channel)s, %(value)s, %(norm)s, %(cls)s, %(prov)s, %(url)s,
                        %(excerpt)s, %(status)s, %(tier)s)
                on conflict (org_id, channel, value_norm, person_id) do nothing
                """,
                {**params, "org": org_id, "channel": d.channel, "norm": d.value_norm},
            )
        n += 1
    return n
