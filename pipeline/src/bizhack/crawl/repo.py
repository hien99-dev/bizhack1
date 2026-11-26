"""Crawl repository (S5): crawl targets in, page / page_signal / social_profile / org_identifier out."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from .extract import EXTRACTOR_VERSION
from .site import CrawledPage, SiteCrawl
from .state import fetch_all

PAGE_TTL_DAYS = 90


class CrawlTarget(BaseModel):
    model_config = ConfigDict(frozen=True)

    org_id: UUID
    country: str
    name_orig: str
    website_url: str | None = None
    site_key: str | None = None
    has_social: bool = False
    fresh_pages: int = 0


class StoredPage(BaseModel):
    """A page row joined with its signals (what S6-S10 read back)."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    org_id: UUID | None
    url_canonical: str
    final_url: str | None
    kind: str
    storage_key: str | None
    text_len: int | None = None
    fetched_at: datetime
    jsonld_events: list[dict[str, Any]] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    socials: list[str] = Field(default_factory=list)

    @property
    def url(self) -> str:
        return self.final_url or self.url_canonical


_ORG_PAGES_SQL = """
select distinct on (p.url_canonical)
       p.id, p.org_id, p.url_canonical, p.final_url, p.kind, p.storage_key, p.text_len, p.fetched_at,
       coalesce(s.jsonld_events, '[]'::jsonb) as jsonld_events,
       coalesce(s.emails, '{}') as emails, coalesce(s.phones, '{}') as phones,
       coalesce(s.socials, '{}') as socials
from page p
left join page_signal s on s.page_id = p.id
where p.org_id = %(org)s
  and (p.expires_at is null or p.expires_at > now() or %(stale_ok)s)
order by p.url_canonical, p.fetched_at desc
"""


async def load_targets(conn: AsyncConnection[Any], org_ids: Sequence[UUID]) -> list[CrawlTarget]:
    if not org_ids:
        return []
    rows = await fetch_all(
        conn,
        """
        select o.id as org_id, o.country, o.name_orig, o.website_url, o.site_key,
               exists (select 1 from social_profile sp where sp.org_id = o.id) as has_social,
               (select count(*) from page p where p.org_id = o.id
                  and p.expires_at > now())::int as fresh_pages
        from org o where o.id = any(%s::uuid[])
        """,
        (list(org_ids),),
    )
    by_id = {r["org_id"]: CrawlTarget.model_validate(r) for r in rows}
    return [by_id[i] for i in org_ids if i in by_id]


async def load_org_pages(
    conn: AsyncConnection[Any], org_id: UUID, *, stale_ok: bool = True
) -> list[StoredPage]:
    """Latest row per URL for the org (expired rows too unless `stale_ok` is False)."""
    rows = await fetch_all(conn, _ORG_PAGES_SQL, {"org": org_id, "stale_ok": stale_ok})
    order = {"home": 0, "events": 1, "about": 2, "team": 3, "contact": 4, "other": 5, "pdf_plan": 6}
    pages = [StoredPage.model_validate(r) for r in rows]
    return sorted(pages, key=lambda p: (order.get(p.kind, 9), p.url_canonical))


async def save_page(
    conn: AsyncConnection[Any],
    org_id: UUID,
    page: CrawledPage,
    storage_key: str,
    *,
    ttl_days: int = PAGE_TTL_DAYS,
) -> UUID:
    ex = page.extract
    cur = await conn.execute(
        """
        insert into page (org_id, url_canonical, final_url, kind, http_status, content_hash, script, lang,
                          render_mode, text_len, storage_key, lastmod, fetched_at, expires_at)
        values (%s, %s, %s, %s, %s, %s, %s, %s, 'http', %s, %s, %s, %s, %s)
        on conflict (url_canonical, content_hash) do update set
          org_id = excluded.org_id, final_url = excluded.final_url, kind = excluded.kind,
          http_status = excluded.http_status, script = excluded.script, lang = excluded.lang,
          text_len = excluded.text_len, storage_key = excluded.storage_key,
          lastmod = coalesce(excluded.lastmod, page.lastmod), fetched_at = excluded.fetched_at,
          expires_at = excluded.expires_at
        returning id
        """,
        (
            org_id,
            page.url_canonical,
            page.final_url,
            page.kind,
            page.status,
            ex.content_hash,
            ex.script,
            ex.lang[:16] if ex.lang else None,
            len(ex.text),
            storage_key,
            page.lastmod,
            page.fetched_at,
            page.fetched_at + timedelta(days=ttl_days),
        ),  # fmt: skip
    )
    row = await cur.fetchone()
    assert row is not None
    page_id: UUID = row[0]
    events = [e.model_dump(mode="json") for e in ex.events]
    await conn.execute(
        """
        insert into page_signal (page_id, jsonld_events, dates, socials, emails, phones, ids,
                                 extractor_version, extracted_at)
        values (%s, %s, %s, %s, %s, %s, %s, %s, now())
        on conflict (page_id) do update set
          jsonld_events = excluded.jsonld_events, dates = excluded.dates, socials = excluded.socials,
          emails = excluded.emails, phones = excluded.phones, ids = excluded.ids,
          extractor_version = excluded.extractor_version, extracted_at = now()
        """,
        (
            page_id,
            Jsonb(events),
            ex.dates,
            [s.url for s in ex.socials],
            ex.emails,
            ex.phones,
            Jsonb({scheme: value for scheme, value in ex.registry_ids}),
            EXTRACTOR_VERSION,
        ),  # fmt: skip
    )
    return page_id


SITE_LINK_METHOD = "site_link"  # = bizhack.social.match.LINKED_METHODS member: the org's own site links it


async def save_socials(conn: AsyncConnection[Any], org_id: UUID, crawl: SiteCrawl) -> int:
    """Profiles the org's own pages link to (match_method site_link, score 1.0). A handle already
    owned by another org keeps its owner, method and score (shared agency/chain links never move a
    profile), and so does a profile S8 already fetched and judged."""
    n = 0
    for s in crawl.socials:
        await conn.execute(
            """
            insert into social_profile (org_id, platform, handle, url, match_method, match_score)
            values (%s, %s, %s, %s, %s, 1.0)
            on conflict (platform, handle) do update set
              org_id = coalesce(social_profile.org_id, excluded.org_id),
              url = coalesce(social_profile.url, excluded.url),
              match_method = case
                when social_profile.fetched_at is null
                     and (social_profile.org_id is null or social_profile.org_id = excluded.org_id)
                  then excluded.match_method
                else social_profile.match_method end,
              match_score = case
                when social_profile.fetched_at is null
                     and (social_profile.org_id is null or social_profile.org_id = excluded.org_id)
                  then greatest(coalesce(social_profile.match_score, 0), excluded.match_score)
                else social_profile.match_score end
            """,
            (org_id, s.platform, s.handle, s.url, SITE_LINK_METHOD),
        )
        n += 1
    return n


async def save_identifiers(conn: AsyncConnection[Any], org_id: UUID, country: str, crawl: SiteCrawl) -> int:
    """Checksum-valid registry IDs printed on the org's own pages, for the org's country only."""
    ids = {(s, v) for p in crawl.pages for s, v in p.extract.registry_ids if s.startswith(f"{country}_")}
    n = 0
    for scheme, value in sorted(ids):
        cur = await conn.execute(
            "insert into org_identifier (org_id, scheme, value) values (%s, %s, %s) "
            "on conflict (scheme, value) do nothing",
            (org_id, scheme, value),
        )
        n += cur.rowcount
    return n
