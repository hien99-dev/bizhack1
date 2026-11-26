"""S5 batch entry point: process_crawl(campaign_id, org_ids, gateway, db).

released -> fetching -> fetched. An org without a usable website, or whose homepage fails, still
ends in 'fetched' (with last_error_class no_website / fetch:<error> / render_needed) so S6 can route
it to the social stage or to no_signal; only unexpected exceptions end in 'failed'. Pages crawled
within the TTL (any campaign) are reused: the crawl is shared, not per campaign.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import structlog

from bizhack.countries import get_pack
from bizhack.gateway.pgconn import AsyncDB
from bizhack.lexicon import PathLexicon, default_lexicon_dir, load_paths

from . import repo
from .fetch import Fetcher
from .site import SiteCrawl, crawl_site
from .state import StageReport, Tx, claim, load_campaign, set_status
from .store import BlobStore, default_blob_store, page_text_key, put_text

log = structlog.get_logger("bizhack.crawl")

DEFAULT_CONCURRENCY = 8
BLOB_GRACE_DAYS = 30  # page text outlives its page row's TTL a little


def default_paths() -> PathLexicon:
    return load_paths(default_lexicon_dir() / "paths.yaml")


async def store_crawl(tx: Tx, store: BlobStore, org_id: UUID, country: str, crawl: SiteCrawl) -> list[UUID]:
    """Write texts to the blob store, then page/page_signal/social/identifier rows in one transaction."""
    keys: dict[str, str] = {}
    for page in crawl.pages:
        key = page_text_key(page.extract.content_hash)
        if key not in keys.values():
            expires = page.fetched_at + timedelta(days=repo.PAGE_TTL_DAYS + BLOB_GRACE_DAYS)
            await put_text(store, key, page.extract.text, expires_at=expires)
        keys[page.url_canonical] = key
    async with tx() as conn:
        ids = [await repo.save_page(conn, org_id, p, keys[p.url_canonical]) for p in crawl.pages]
        await repo.save_socials(conn, org_id, crawl)
        await repo.save_identifiers(conn, org_id, country, crawl)
    return ids


async def process_crawl(
    campaign_id: UUID,
    org_ids: Sequence[UUID] | None = None,
    gateway: Any = None,
    db: AsyncDB | None = None,
    *,
    fetcher: Fetcher | None = None,
    store: BlobStore | None = None,
    paths: PathLexicon | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
    limit: int = 200,
    refresh: bool = False,
    now: datetime | None = None,
) -> StageReport:
    """Crawl released orgs. `gateway` is accepted for a uniform signature; self-hosted fetching
    costs nothing and is not ledgered. Pass a pool as `db` for concurrency > 1."""
    if db is None:
        raise ValueError("process_crawl needs db (an AsyncConnectionPool or AsyncConnection)")
    tx = Tx(db)
    report = StageReport(stage="crawl", campaign_id=campaign_id)
    async with tx() as conn:
        campaign = await load_campaign(conn, campaign_id)
        claimed = await claim(conn, campaign_id, org_ids, ["released"], "fetching", limit=limit)
        targets = await repo.load_targets(conn, claimed)
    report.claimed = len(claimed)
    if not targets:
        return report
    region = get_pack(campaign.country).phone_region
    paths = paths or default_paths()
    store = store or default_blob_store(db)
    own_fetcher = fetcher is None
    fetcher = fetcher or Fetcher()
    sem = asyncio.Semaphore(tx.concurrency(concurrency))
    requests = 0

    async def one(t: repo.CrawlTarget) -> None:
        nonlocal requests
        async with sem:
            error: str | None = None
            try:
                if t.fresh_pages and not refresh:
                    error = None
                elif not t.website_url:
                    error = "no_website"
                else:
                    crawl = await crawl_site(t.website_url, fetcher, paths, region=region, now=now)
                    requests += crawl.requests
                    if crawl.pages:
                        await store_crawl(tx, store, t.org_id, campaign.country, crawl)
                    if crawl.error:
                        error = "no_website" if crawl.error == "not_a_website" else f"fetch:{crawl.error}"
                    elif crawl.render_needed:
                        error = "render_needed"
                    if crawl.socials and not crawl.pages:  # e.g. the "website" is an Instagram page
                        async with tx() as conn:
                            await repo.save_socials(conn, t.org_id, crawl)
                async with tx() as conn:
                    await set_status(conn, campaign_id, t.org_id, "fetched", expect="fetching", error=error)
                report.count("fetched", error)
            except Exception as exc:
                log.exception("crawl.org_failed", org_id=str(t.org_id))
                async with tx() as conn:
                    await set_status(conn, campaign_id, t.org_id, "failed", error=type(exc).__name__[:60])
                report.count("failed", type(exc).__name__)

    try:
        await asyncio.gather(*(one(t) for t in targets))
    finally:
        if own_fetcher:
            await fetcher.aclose()
    report.details["requests"] = requests
    report.details["at"] = (now or datetime.now(UTC)).isoformat()
    return report
