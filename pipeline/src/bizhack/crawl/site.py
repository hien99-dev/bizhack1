"""Crawl one org website (S5): homepage + sitemap -> lexicon page selection -> at most 5 pages.

Request budget (default 6 per org, robots.txt excluded): homepage (1; an https connect failure
retries once over http), the sitemap named in robots.txt or /sitemap.xml (1, plus 1 child of a
sitemap index while at least 3 requests stay free for pages), then the selected pages.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field

from bizhack.lexicon import PathLexicon, select_pages
from bizhack.normalise import classify_url, site_key

from .extract import PageExtract, SocialLink, canonical_url, extract_page, socials_from_urls
from .fetch import Fetcher, FetchResult, origin
from .sitemap import parse_sitemap, pick_child_sitemap

MAX_REQUESTS_PER_ORG = 6
MAX_PAGES = 5
MIN_PAGE_REQUESTS_AFTER_SITEMAP = 3


class CrawledPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str  # requested
    final_url: str
    url_canonical: str
    status: int | None
    kind: str  # home | events | about | contact | team | other
    score: float = 0.0
    lastmod: datetime | None = None
    fetched_at: datetime
    extract: PageExtract


class SiteCrawl(BaseModel):
    model_config = ConfigDict(frozen=True)

    home_url: str
    pages: list[CrawledPage] = Field(default_factory=list)
    requests: int = 0
    error: str | None = None  # homepage failure: not_a_website | robots | timeout | connect | http | ...
    render_needed: bool = False
    redirected_to: str | None = None  # final homepage URL when it left the org's site
    socials: list[SocialLink] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.pages)


def normalise_home(url: str) -> str:
    """Absolute homepage URL: https:// when the scheme is missing, '/' for a bare host."""
    url = (url or "").strip()
    if "://" not in url:
        url = "https://" + url.lstrip("/")
    scheme, _, rest = url.partition("://")
    return url if "/" in rest else f"{scheme}://{rest}/"


class _Budget:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0

    @property
    def left(self) -> int:
        return self.limit - self.used

    def take(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


async def _fetch_home(fetcher: Fetcher, home: str, budget: _Budget) -> FetchResult:
    budget.take()
    res = await fetcher.fetch(home)
    if res.error == "connect" and home.startswith("https://") and budget.take():
        fallback = "http://" + home.removeprefix("https://")
        res2 = await fetcher.fetch(fallback)
        if res2.ok or res2.status is not None:
            return res2
    return res


async def _sitemap_candidates(
    fetcher: Fetcher, base_url: str, budget: _Budget
) -> list[tuple[str, str | None, str | None]]:
    rules = await fetcher.robots(base_url)
    sitemap_url = rules.sitemaps[0] if rules.sitemaps else f"{origin(base_url)}/sitemap.xml"
    if budget.left <= MIN_PAGE_REQUESTS_AFTER_SITEMAP - 1 or not budget.take():
        return []
    res = await fetcher.fetch(sitemap_url, xml=True)
    if not res.ok:
        return []
    sm = parse_sitemap(res.text)
    if sm.is_index and budget.left > MIN_PAGE_REQUESTS_AFTER_SITEMAP:
        child = pick_child_sitemap(sm.children)
        if child and budget.take():
            res = await fetcher.fetch(child, xml=True)
            sm = parse_sitemap(res.text) if res.ok else sm
    return [(loc, None, lastmod) for loc, lastmod in sm.urls]


async def crawl_site(
    website_url: str,
    fetcher: Fetcher,
    paths: PathLexicon,
    *,
    region: str | None = None,
    max_requests: int = MAX_REQUESTS_PER_ORG,
    max_pages: int = MAX_PAGES,
    now: datetime | None = None,
) -> SiteCrawl:
    """Fetch and extract an org's site. Never raises for network problems (see SiteCrawl.error)."""
    now = now or datetime.now(UTC)
    today: date = now.date()
    home = normalise_home(website_url)
    if classify_url(home) != "website" or site_key(home) is None:
        return SiteCrawl(home_url=home, error="not_a_website", socials=socials_from_urls([home]))
    budget = _Budget(max_requests)
    res = await _fetch_home(fetcher, home, budget)
    if not res.ok:
        return SiteCrawl(home_url=home, requests=budget.used, error=res.error or "http")

    final = res.final_url
    redirected = None
    if site_key(final) != site_key(home):
        redirected = final
        if classify_url(final) != "website":  # the "website" is a Facebook/Instagram page
            return SiteCrawl(
                home_url=home,
                requests=budget.used,
                error="redirect_social",
                redirected_to=final,
                socials=socials_from_urls([final]),
            )
    home_extract = extract_page(res.text, final, region=region, ref_date=today)
    pages = [
        CrawledPage(
            url=home,
            final_url=final,
            url_canonical=canonical_url(final),
            status=res.status,
            kind="home",
            fetched_at=now,
            extract=home_extract,
        )  # fmt: skip
    ]

    candidates: list[tuple[str, str | None, str | None]] = [(u, a, None) for u, a in home_extract.links]
    candidates += await _sitemap_candidates(fetcher, final, budget)
    selected = select_pages(final, candidates, paths, max_pages=min(max_pages, budget.left), now=now)

    async def one(page_url: str, kind: str, score: float, lastmod: datetime | None) -> CrawledPage | None:
        if not await fetcher.allowed(page_url) or not budget.take():
            return None
        r = await fetcher.fetch(page_url, check_robots=False)
        if not r.ok or site_key(r.final_url) != site_key(final):
            return None
        return CrawledPage(
            url=page_url, final_url=r.final_url, url_canonical=canonical_url(r.final_url), status=r.status,
            kind=kind, score=score, lastmod=lastmod, fetched_at=now,
            extract=extract_page(r.text, r.final_url, region=region, ref_date=today),
        )  # fmt: skip

    fetched = await asyncio.gather(*(one(p.url, p.kind, p.score, p.lastmod) for p in selected))
    seen = {pages[0].url_canonical}
    for page in fetched:
        if page is not None and page.url_canonical not in seen:
            seen.add(page.url_canonical)
            pages.append(page)

    socials: dict[tuple[str, str], SocialLink] = {}
    for page in pages:
        for s in page.extract.socials:
            socials.setdefault((s.platform, s.handle), s)
    return SiteCrawl(
        home_url=home,
        pages=pages,
        requests=budget.used,
        render_needed=home_extract.render_needed,
        redirected_to=redirected,
        socials=list(socials.values()),
    )
