"""S1/S2 persistence: campaign reads and the org / source_record / identifier / contact / social /
campaign_org upserts for discovered places (plain SQL against db/migrations)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from bizhack.discovery.candidate import ADAPTER_NAME, LICENCE, OrgCandidate
from bizhack.discovery.dedupe import MATCH_RADIUS_M, ExistingOrg, MatchDecision

type Conn = AsyncConnection[Any]


async def fetch_campaign(conn: Conn, campaign_id: UUID) -> dict[str, Any] | None:
    """The campaign row as a dict (every column, including ones added by later migrations)."""
    cur = await conn.execute("select to_jsonb(c) from campaign c where c.id = %s", [campaign_id])
    row = await cur.fetchone()
    return dict(row[0]) if row else None


async def latest_spec(conn: Conn, campaign_id: UUID) -> dict[str, Any] | None:
    cur = await conn.execute(
        "select to_jsonb(s) from campaign_spec s where s.campaign_id = %s order by s.version desc limit 1",
        [campaign_id],
    )
    row = await cur.fetchone()
    return dict(row[0]) if row else None


async def lock_country(conn: Conn, country: str) -> None:
    """Serialise org resolution per country across workers (transaction-scoped)."""
    await conn.execute("select pg_advisory_xact_lock(hashtext(%s))", [f"bizhack:org_resolve:{country}"])


_NEIGHBOURS_SQL = """
with ids as (
  select org_id from org_identifier
  where (scheme = 'PLACE_ID' and value = %(place_id)s) or (scheme = 'GMAPS_CID' and value = %(cid)s)
)
select o.id, o.name_orig, o.country, o.site_key, o.has_own_domain, o.phones_e164, o.parent_org_id,
       o.org_kind,
       case when o.geom is null then null else st_y(o.geom::geometry) end as lat,
       case when o.geom is null then null else st_x(o.geom::geometry) end as lng,
       coalesce((select array_agg(i.scheme || '=' || i.value) from org_identifier i
                 where i.org_id = o.id and i.scheme in ('PLACE_ID', 'GMAPS_CID')), '{}') as idents
from org o
where o.country = %(country)s
  and (
    o.id in (select org_id from ids)
    or (%(site_key)s::text is not null and o.has_own_domain and o.site_key = %(site_key)s)
    or (cardinality(%(phones)s::text[]) > 0 and o.phones_e164 && %(phones)s::text[])
    or (%(lat)s::float8 is not null and o.geom is not null
        and st_dwithin(o.geom, st_setsrid(st_makepoint(%(lng)s, %(lat)s), 4326)::geography, %(radius)s))
  )
limit 200
"""


async def find_neighbours(
    conn: Conn, cand: OrgCandidate, *, radius_m: float = MATCH_RADIUS_M
) -> list[ExistingOrg]:
    """Existing orgs sharing an identifier, own-domain site_key or phone, or within the radius."""
    params = {
        "place_id": cand.place_id or "",
        "cid": cand.cid or "",
        "country": cand.country,
        "site_key": cand.site_key if cand.has_own_domain else None,
        "phones": list(cand.phones_e164),
        "lat": cand.lat,
        "lng": cand.lng,
        "radius": radius_m,
    }
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(_NEIGHBOURS_SQL, params)
        rows = await cur.fetchall()
    out = []
    for r in rows:
        idents = frozenset(tuple(x.split("=", 1)) for x in r["idents"] or ())
        out.append(
            ExistingOrg(
                id=r["id"],
                name_orig=r["name_orig"],
                country=r["country"],
                site_key=r["site_key"],
                has_own_domain=r["has_own_domain"],
                phones_e164=tuple(r["phones_e164"] or ()),
                lat=r["lat"],
                lng=r["lng"],
                parent_org_id=r["parent_org_id"],
                org_kind=r["org_kind"],
                identifiers=idents,  # type: ignore[arg-type]
            )
        )
    return out


def _point_sql(cand: OrgCandidate) -> tuple[str, list[Any]]:
    if cand.lat is None or cand.lng is None:
        return "null::geography", []
    return "st_setsrid(st_makepoint(%s, %s), 4326)::geography", [cand.lng, cand.lat]


_ORG_FIELDS = (
    "name_orig", "script", "name_latn", "key_ascii_dj", "key_ascii_d", "key_digraph", "city", "address",
    "website_url", "website_domain", "site_key", "phones_e164", "geom",
)  # fmt: skip


def filled_fields(cand: OrgCandidate) -> list[str]:
    """Org fields a new org gets from this candidate (for org.prov)."""
    values = {
        "name_orig": cand.name_orig, "script": cand.script, "name_latn": cand.name_latn,
        "key_ascii_dj": cand.key_ascii_dj, "key_ascii_d": cand.key_ascii_d, "key_digraph": cand.key_digraph,
        "city": cand.city, "address": cand.address, "website_url": cand.website_url,
        "website_domain": cand.website_domain, "site_key": cand.site_key, "phones_e164": cand.phones_e164,
        "geom": cand.lat,
    }  # fmt: skip
    return [f for f in _ORG_FIELDS if values[f]]


async def insert_org(conn: Conn, cand: OrgCandidate, decision: MatchDecision) -> UUID:
    point, point_args = _point_sql(cand)
    branch = decision.action == "branch"
    cur = await conn.execute(
        f"""
        insert into org (country, org_kind, parent_org_id, icp_class, icp_types, name_orig, script, name_latn,
                         key_ascii_dj, key_ascii_d, key_digraph, acronym_keys, legal_form, city, address,
                         geom, website_url, website_domain, site_key, has_own_domain, phones_e164, status,
                         refreshed_at)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, {point},
                %s, %s, %s, %s, %s, %s, now())
        returning id
        """,
        [
            cand.country, "location" if branch else "legal_entity", decision.org_id if branch else None,
            cand.icp_class, list(cand.icp_types), cand.name_orig, cand.script, cand.name_latn,
            cand.key_ascii_dj, cand.key_ascii_d, cand.key_digraph, list(cand.acronym_keys), cand.legal_form,
            cand.city, cand.address, *point_args, cand.website_url, cand.website_domain, cand.site_key,
            cand.has_own_domain, list(cand.phones_e164), cand.status,
        ],
    )  # fmt: skip
    row = await cur.fetchone()
    assert row is not None
    return row[0]


async def merge_org(conn: Conn, org_id: UUID, cand: OrgCandidate) -> list[str]:
    """Fill empty fields of an existing org from the candidate; union icp_types and phones.

    Never overwrites a value another source set (registry data wins). Returns the filled fields.
    """
    point, point_args = _point_sql(cand)
    cur = await conn.execute(
        f"""
        with old as (select * from org where id = %s for update)
        update org o set
          icp_types = array(select distinct unnest(o.icp_types || %s::text[]) order by 1),
          icp_class = coalesce(o.icp_class, %s),
          script = coalesce(o.script, %s),
          name_latn = coalesce(o.name_latn, %s),
          key_ascii_dj = coalesce(o.key_ascii_dj, %s),
          key_ascii_d = coalesce(o.key_ascii_d, %s),
          key_digraph = coalesce(o.key_digraph, %s),
          acronym_keys = case when cardinality(o.acronym_keys) = 0 then %s::text[] else o.acronym_keys end,
          legal_form = coalesce(o.legal_form, %s),
          city = coalesce(o.city, %s),
          address = coalesce(o.address, %s),
          geom = coalesce(o.geom, {point}),
          website_url = coalesce(o.website_url, %s),
          website_domain = coalesce(o.website_domain, %s),
          site_key = coalesce(o.site_key, %s),
          has_own_domain = coalesce(o.has_own_domain, %s),
          phones_e164 = array(select p from unnest(o.phones_e164 || %s::text[]) with ordinality t(p, n)
                              group by p order by min(n)),
          refreshed_at = now()
        from old
        where o.id = old.id
        returning (old.city is null and o.city is not null) as city,
                  (old.address is null and o.address is not null) as address,
                  (old.geom is null and o.geom is not null) as geom,
                  (old.website_url is null and o.website_url is not null) as website_url,
                  (old.site_key is null and o.site_key is not null) as site_key,
                  (cardinality(o.phones_e164) > cardinality(old.phones_e164)) as phones_e164
        """,
        [
            org_id, list(cand.icp_types), cand.icp_class, cand.script, cand.name_latn, cand.key_ascii_dj,
            cand.key_ascii_d, cand.key_digraph, list(cand.acronym_keys), cand.legal_form, cand.city,
            cand.address, *point_args, cand.website_url, cand.website_domain, cand.site_key,
            cand.has_own_domain, list(cand.phones_e164),
        ],
    )  # fmt: skip
    row = await cur.fetchone()
    if row is None:
        raise LookupError(f"org {org_id} vanished during merge")
    names = ("city", "address", "geom", "website_url", "site_key", "phones_e164")
    return [n for n, filled in zip(names, row, strict=True) if filled]


async def insert_source_record(
    conn: Conn,
    cand: OrgCandidate,
    org_id: UUID,
    decision: MatchDecision,
    *,
    adapter: str = ADAPTER_NAME,
    adapter_version: str = "1",
) -> UUID:
    cur = await conn.execute(
        """
        insert into source_record (adapter, adapter_version, source_key, country, licence, kind, payload,
                                   payload_hash, org_id, match_method, match_score)
        values (%s, %s, %s, %s, %s, 'maps', %s, %s, %s, %s, %s)
        on conflict (adapter, source_key, payload_hash) do update
          set fetched_at = now(), org_id = excluded.org_id, match_method = excluded.match_method,
              match_score = excluded.match_score
        returning id
        """,
        [
            adapter, adapter_version, cand.source_key, cand.country, LICENCE, Jsonb(cand.payload),
            cand.payload_hash, org_id, decision.method, decision.score,
        ],
    )  # fmt: skip
    row = await cur.fetchone()
    assert row is not None
    return row[0]


async def set_provenance(conn: Conn, org_id: UUID, fields: list[str], source_record_id: UUID) -> None:
    """org.prov: field -> source_record.id for the fields this record supplied (existing keys win)."""
    if not fields:
        return
    prov = {f: str(source_record_id) for f in fields}
    await conn.execute("update org set prov = %s::jsonb || prov where id = %s", [Jsonb(prov), org_id])


async def upsert_identifiers(
    conn: Conn, org_id: UUID, cand: OrgCandidate, source_record_id: UUID, *, with_domain: bool
) -> int:
    """PLACE_ID, GMAPS_CID and (own domains, not chain branches) DOMAIN; existing keys stay put."""
    rows = [("PLACE_ID", cand.place_id), ("GMAPS_CID", cand.cid)]
    if with_domain and cand.has_own_domain and cand.site_key:
        rows.append(("DOMAIN", cand.site_key))
    added = 0
    for scheme, value in rows:
        if not value:
            continue
        cur = await conn.execute(
            """
            insert into org_identifier (org_id, scheme, value, source_record_id) values (%s, %s, %s, %s)
            on conflict (scheme, value) do nothing
            """,
            [org_id, scheme, value, source_record_id],
        )
        added += cur.rowcount or 0
    return added


async def upsert_contacts(conn: Conn, org_id: UUID, cand: OrgCandidate) -> int:
    """Org-level contact_point candidates; an existing row (any provenance) is kept as is."""
    added = 0
    for c in cand.contacts:
        cur = await conn.execute(
            """
            insert into contact_point
              (org_id, channel, value, value_norm, email_class, provenance, source_url)
            values (%s, %s, %s, %s, %s, %s, %s)
            on conflict (org_id, channel, value_norm, person_id) do nothing
            """,
            [org_id, c.channel, c.value, c.value_norm, c.email_class, c.provenance, c.source_url],
        )
        added += cur.rowcount or 0
    return added


async def upsert_socials(conn: Conn, org_id: UUID, cand: OrgCandidate) -> int:
    """social_profile rows from the place's website / Maps listing.

    A handle already linked to another org is ambiguous (agency footers, mall pages): it keeps its
    org but is marked match_method='ambiguous_shared' with a low score for S8 to re-check.
    """
    added = 0
    for s in cand.socials:
        cur = await conn.execute(
            """
            insert into social_profile (org_id, platform, handle, url, match_method, match_score)
            values (%s, %s, %s, %s, %s, %s)
            on conflict (platform, handle) do update set
              org_id = coalesce(social_profile.org_id, excluded.org_id),
              url = coalesce(social_profile.url, excluded.url),
              match_method = case
                when social_profile.org_id is null or social_profile.org_id = excluded.org_id then
                  case when coalesce(social_profile.match_score, 0) >= excluded.match_score
                       then social_profile.match_method else excluded.match_method end
                else 'ambiguous_shared' end,
              match_score = case
                when social_profile.org_id is null or social_profile.org_id = excluded.org_id then
                  greatest(coalesce(social_profile.match_score, 0), excluded.match_score)
                else least(coalesce(social_profile.match_score, 0.2), 0.2) end
            returning (xmax = 0) as inserted
            """,
            [org_id, s.platform, s.handle, s.url, s.method, s.score],
        )
        row = await cur.fetchone()
        added += int(bool(row and row[0]))
    return added


async def upsert_campaign_org(
    conn: Conn,
    campaign_id: UUID,
    org_id: UUID,
    *,
    priority: float,
    stratum: str | None,
    cost_usd: float = 0.0,
) -> bool:
    """campaign_org (status 'candidate'); an existing row keeps its status, the higher priority wins."""
    cur = await conn.execute(
        """
        insert into campaign_org (campaign_id, org_id, status, priority, stratum, cost_usd)
        values (%s, %s, 'candidate', %s, %s, %s)
        on conflict (campaign_id, org_id) do update set
          priority = greatest(campaign_org.priority, excluded.priority),
          stratum = coalesce(campaign_org.stratum, excluded.stratum),
          cost_usd = campaign_org.cost_usd + excluded.cost_usd
        returning (xmax = 0) as inserted
        """,
        [campaign_id, org_id, priority, stratum, round(cost_usd, 6)],
    )
    row = await cur.fetchone()
    return bool(row and row[0])


async def org_ids_for_campaign(conn: Conn, campaign_id: UUID) -> list[UUID]:
    cur = await conn.execute(
        "select org_id from campaign_org where campaign_id = %s order by priority desc, created_at",
        [campaign_id],
    )
    return [r[0] for r in await cur.fetchall()]
