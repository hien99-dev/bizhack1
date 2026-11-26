"""S5 crawl: polite fetching, page selection, extraction and page storage.

Also hosts the campaign_org state machine helpers (``bizhack.crawl.state``) that every stage
entry point (S5-S11) uses.
"""

from __future__ import annotations

from .extract import (
    EXTRACTOR_VERSION,
    RENDER_NEEDED_CHARS,
    JsonLdEvent,
    PageExtract,
    SocialLink,
    canonical_url,
    extract_page,
    headings_from_markdown,
    jsonld_events,
    parse_jsonld_blocks,
)
from .fetch import DEFAULT_USER_AGENT, Fetcher, FetchResult, RobotRules, parse_robots
from .repo import CrawlTarget, StoredPage, load_org_pages
from .site import MAX_PAGES, MAX_REQUESTS_PER_ORG, CrawledPage, SiteCrawl, crawl_site
from .sitemap import Sitemap, parse_sitemap, pick_child_sitemap
from .stage import process_crawl
from .state import Campaign, StageReport, Tx, claim, load_campaign, set_status
from .store import (
    BlobStore,
    MemoryBlobStore,
    default_blob_store,
    get_text,
    page_text_key,
    put_text,
)

__all__ = [
    "DEFAULT_USER_AGENT",
    "EXTRACTOR_VERSION",
    "MAX_PAGES",
    "MAX_REQUESTS_PER_ORG",
    "RENDER_NEEDED_CHARS",
    "BlobStore",
    "Campaign",
    "CrawlTarget",
    "CrawledPage",
    "FetchResult",
    "Fetcher",
    "JsonLdEvent",
    "MemoryBlobStore",
    "PageExtract",
    "RobotRules",
    "SiteCrawl",
    "Sitemap",
    "SocialLink",
    "StageReport",
    "StoredPage",
    "Tx",
    "canonical_url",
    "claim",
    "crawl_site",
    "default_blob_store",
    "extract_page",
    "get_text",
    "headings_from_markdown",
    "jsonld_events",
    "load_campaign",
    "load_org_pages",
    "page_text_key",
    "parse_jsonld_blocks",
    "parse_robots",
    "parse_sitemap",
    "pick_child_sitemap",
    "process_crawl",
    "put_text",
    "set_status",
]
