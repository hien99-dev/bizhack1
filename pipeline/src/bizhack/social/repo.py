"""S8 persistence: Instagram targets, fetched profiles (source_record + social_profile), posts, contacts."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from bizhack.email.classify import classify_email
from bizhack.gateway.adapters.instagram import IgProfile
from bizhack.gateway.hashing import canonical_json, sha256_hex
from bizhack.normalise import parse_social
from bizhack.social.match import LINKED_METHODS, OrgLinks, ProfileMatch, profile_phones

type Conn = AsyncConnection[Any]

ADAPTER = "apify_instagram_profile"
LICENCE = "instagram-public-profile"


@dataclass(frozen=True)
class ProfileRow:
    id: UUID
    handle: str
    url: str | None
    match_method: str | None
    match_score: float | None
    fetched_at: datetime | None


@dataclass(frozen=True)
class OrgTarget:
    org_id: UUID
    country: str
    name: str
    links: OrgLinks
    profiles: list[ProfileRow] = field(default_factory=list)


async def load_targets(conn: Conn, org_ids: list[UUID]) -> list[OrgTarget]:
    """Orgs with their Instagram social_profile rows and the IG handles their own pages link."""
    if not org_ids:
        return []
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            "select id, country, name_orig, site_key, has_own_domain, phones_e164 from org"
            " where id = any(%s)",
            [org_ids],
        )
        orgs = await cur.fetchall()
        await cur.execute(
            """
            select id, org_id, handle, url, match_method, match_score, fetched_at from social_profile
            where platform = 'instagram' and org_id = any(%s) order by match_score desc nulls last, handle
            """,
            [org_ids],
        )
        profiles = await cur.fetchall()
        await cur.execute(
            """
            select p.org_id, s.url from page p join page_signal ps on ps.page_id = p.id
            cross join lateral unnest(ps.socials) as s(url)
            where p.org_id = any(%s)
            """,
            [org_ids],
        )
        page_links = await cur.fetchall()
    linked: dict[UUID, set[str]] = {}
    for row in profiles:
        if row["match_method"] in LINKED_METHODS:
            linked.setdefault(row["org_id"], set()).add(row["handle"])
    for row in page_links:
        ref = parse_social(row["url"])
        if ref and ref.platform == "instagram" and ref.kind == "profile" and ref.handle:
            linked.setdefault(row["org_id"], set()).add(ref.handle)
    from bizhack.countries import get_pack

    out = []
    for o in orgs:
        try:
            region = get_pack(o["country"]).phone_region
        except ValueError:
            region = o["country"]
        links = OrgLinks(
            org_id=o["id"],
            site_key=o["site_key"],
            has_own_domain=o["has_own_domain"],
            phones_e164=tuple(o["phones_e164"] or ()),
            linked_handles=frozenset(linked.get(o["id"], ())),
            phone_region=region,
        )
        rows = [
            ProfileRow(p["id"], p["handle"], p["url"], p["match_method"], p["match_score"], p["fetched_at"])
            for p in profiles
            if p["org_id"] == o["id"]
        ]
        out.append(OrgTarget(o["id"], o["country"], o["name_orig"], links, rows))
    return out


def _payload(profile: IgProfile) -> dict[str, Any]:
    return {**profile.raw, "_posts": len(profile.latest_posts)}


async def store_profile(
    conn: Conn,
    target: OrgTarget,
    row: ProfileRow,
    profile: IgProfile,
    match: ProfileMatch,
    *,
    ttl_days: int = 90,
    campaign_id: UUID | None = None,
    cost_share_usd: float = 0.0,
) -> dict[str, int]:
    """Write one fetched profile for one org: source_record, social_profile, social_post rows and,
    when the link-graph check accepted the profile, its published e-mail / phones as contacts."""
    stats = {"posts": 0, "contacts": 0}
    if not profile.found:
        await conn.execute(
            """
            update social_profile set fetched_at = now(), match_method = 'not_found', match_score = 0
            where id = %s
            """,
            [row.id],
        )
        return stats
    payload = _payload(profile)
    cur = await conn.execute(
        """
        insert into source_record (adapter, adapter_version, source_key, country, licence, kind, payload,
                                   payload_hash, org_id, match_method, match_score)
        values (%s, '1', %s, %s, %s, 'social', %s, %s, %s, %s, %s)
        on conflict (adapter, source_key, payload_hash) do update
          set fetched_at = now(), org_id = excluded.org_id, match_method = excluded.match_method,
              match_score = excluded.match_score
        returning id
        """,
        [
            ADAPTER, f"instagram:{profile.username}", target.country, LICENCE, Jsonb(payload),
            sha256_hex(canonical_json(payload)), target.org_id, match.method, match.score,
        ],
    )  # fmt: skip
    sr = await cur.fetchone()
    assert sr is not None
    await conn.execute(
        """
        update social_profile set
          platform_id = coalesce(%s, platform_id), url = coalesce(%s, url), followers = %s,
          last_post_at = %s, fetched_at = now(), expires_at = now() + make_interval(days => %s),
          payload_key = %s, match_method = %s, match_score = %s
        where id = %s
        """,
        [
            profile.platform_id, profile.url, profile.followers, profile.last_post_at, ttl_days,
            f"source_record:{sr[0]}", match.method, match.score, row.id,
        ],
    )  # fmt: skip
    for post in profile.latest_posts:
        if not post.url:
            continue
        await conn.execute(
            """
            insert into social_post (profile_id, url, posted_at, text_masked, ocr_masked, expires_at)
            values (%s, %s, %s, %s, %s, now() + make_interval(days => %s))
            on conflict (profile_id, url) do update set
              posted_at = excluded.posted_at, text_masked = excluded.text_masked,
              ocr_masked = excluded.ocr_masked, expires_at = excluded.expires_at
            """,
            [row.id, post.url, post.posted_at, post.caption or None, post.alt, ttl_days],
        )
        stats["posts"] += 1
    if match.accepted:
        stats["contacts"] = await _store_contacts(conn, target, profile)
    if campaign_id is not None and cost_share_usd:
        await conn.execute(
            "update campaign_org set cost_usd = cost_usd + %s where campaign_id = %s and org_id = %s",
            [round(cost_share_usd, 6), campaign_id, target.org_id],
        )
    return stats


async def _store_contacts(conn: Conn, target: OrgTarget, profile: IgProfile) -> int:
    added = 0
    rows: list[tuple[str, str, str, str | None]] = []
    if profile.business_email:
        cls = classify_email(
            profile.business_email,
            target.links.site_key if target.links.has_own_domain else None,
            org_name=target.name,
        )
        rows.append(("email", profile.business_email, profile.business_email, cls.email_class))
    rows += [("phone", p, p, None) for p in profile_phones(profile, target.links.phone_region)]
    for channel, value, norm, email_class in rows:
        cur = await conn.execute(
            """
            insert into contact_point
              (org_id, channel, value, value_norm, email_class, provenance, source_url, excerpt)
            values (%s, %s, %s, %s, %s, 'org_social', %s, %s)
            on conflict (org_id, channel, value_norm, person_id) do nothing
            """,
            [
                target.org_id,
                channel,
                value,
                norm,
                email_class,
                profile.profile_url,
                profile.biography[:300] or None,
            ],
        )
        added += cur.rowcount or 0
    return added


async def campaign_budget(conn: Conn, campaign_id: UUID) -> float | None:
    cur = await conn.execute("select budget_usd from campaign where id = %s", [campaign_id])
    row = await cur.fetchone()
    return float(row[0]) if row and row[0] is not None else None


async def instagram_candidates(conn: Conn, campaign_id: UUID, *, limit: int | None = None) -> list[UUID]:
    """Campaign orgs with a usable Instagram handle whose verdict is missing, uncertain or no_signal,
    highest priority first."""
    cur = await conn.execute(
        """
        select co.org_id
        from campaign_org co
        join social_profile sp on sp.org_id = co.org_id and sp.platform = 'instagram'
        left join verdict v on v.id = co.verdict_id
        where co.campaign_id = %s
          and (v.id is null or v.verdict in ('uncertain', 'no_signal'))
          and coalesce(sp.match_method, '') not in ('ambiguous_shared', 'not_found')
        group by co.org_id, co.priority
        order by co.priority desc, co.org_id
        limit %s
        """,
        [campaign_id, limit],
    )
    return [r[0] for r in await cur.fetchall()]


async def social_blocks(
    conn: Conn, org_id: UUID, *, min_match_score: float, max_posts: int
) -> list[dict[str, Any]]:
    """Accepted Instagram profiles of an org with their bio payload and latest posts."""
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            """
            select sp.id, sp.handle, sp.url, sp.match_score, sr.payload
            from social_profile sp
            left join source_record sr on sr.id = case
              when sp.payload_key like 'source_record:%%' then substr(sp.payload_key, 15)::uuid end
            where sp.org_id = %s and sp.platform = 'instagram' and sp.fetched_at is not null
              and coalesce(sp.match_score, 0) >= %s
            order by sp.match_score desc, sp.handle
            """,
            [org_id, min_match_score],
        )
        profiles = await cur.fetchall()
        for p in profiles:
            await cur.execute(
                """
                select url, posted_at, text_masked, ocr_masked from social_post
                where profile_id = %s and (expires_at is null or expires_at > now())
                order by posted_at desc nulls last limit %s
                """,
                [p["id"], max_posts],
            )
            p["posts"] = await cur.fetchall()
    return profiles
