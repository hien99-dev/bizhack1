"""S5 fetching and site crawl against a respx-mocked fictional site (no network)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from bizhack.crawl import DEFAULT_USER_AGENT, Fetcher, crawl_site
from bizhack.lexicon import default_lexicon_dir, load_paths

FIX = Path(__file__).parent / "fixtures" / "crawl"
BASE = "https://igraonica-zeka.rs"
NOW = datetime(2026, 11, 26, 12, tzinfo=UTC)
PATHS = load_paths(default_lexicon_dir() / "paths.yaml")


def _html(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def mock_zeka(router: respx.MockRouter, *, robots: httpx.Response | None = None) -> None:
    router.get(f"{BASE}/robots.txt").mock(
        return_value=robots or httpx.Response(200, text=_html("zeka/robots.txt"))
    )
    router.get(f"{BASE}/").respond(200, html=_html("zeka/home.html"))
    router.get(f"{BASE}/sitemap.xml").respond(
        200, text=_html("zeka/sitemap.xml"), headers={"content-type": "application/xml"}
    )
    router.get(f"{BASE}/radionice").respond(200, html=_html("zeka/radionice.html"))
    router.get(f"{BASE}/kontakt").respond(200, html=_html("zeka/kontakt.html"))
    router.get(f"{BASE}/o-nama").respond(200, html=_html("zeka/o-nama.html"))
    router.get(f"{BASE}/rodjendani/").respond(404, html="<h1>404</h1>")


@pytest.fixture
def router():
    with respx.mock(assert_all_called=False) as r:
        yield r


async def test_crawl_site_selects_pages_within_budget(router: respx.MockRouter) -> None:
    mock_zeka(router)
    async with Fetcher() as fetcher:
        crawl = await crawl_site(f"{BASE}/", fetcher, PATHS, region="RS", now=NOW)
    assert crawl.ok and crawl.error is None
    kinds = {p.extract.url: p.kind for p in crawl.pages}
    assert kinds == {
        f"{BASE}/": "home",
        f"{BASE}/radionice": "events",
        f"{BASE}/kontakt": "contact",
        f"{BASE}/o-nama": "about",
    }  # /rodjendani/ was selected but 404s; /galerija and /admin are never fetched
    assert crawl.requests <= 6
    paths = [c.request.url.path for c in router.calls]
    assert paths.count("/robots.txt") == 1
    assert "/galerija" not in paths and not any(p.startswith("/admin") for p in paths)
    assert all(c.request.headers["user-agent"] == DEFAULT_USER_AGENT for c in router.calls)
    assert {(s.platform, s.handle) for s in crawl.socials} >= {("instagram", "igraonica.zeka")}
    radionice = next(p for p in crawl.pages if p.kind == "events")
    assert radionice.lastmod is not None and radionice.lastmod.date().isoformat() == "2026-11-21"
    assert len(radionice.extract.events) == 2


async def test_small_budget_skips_sitemap_and_caps_pages(router: respx.MockRouter) -> None:
    mock_zeka(router)
    async with Fetcher() as fetcher:
        crawl = await crawl_site(BASE, fetcher, PATHS, region="RS", max_requests=3, now=NOW)
    assert crawl.requests == 3
    assert len(crawl.pages) <= 3
    paths = [c.request.url.path for c in router.calls]
    assert "/sitemap.xml" not in paths


async def test_robots_5xx_disallows_everything(router: respx.MockRouter) -> None:
    mock_zeka(router, robots=httpx.Response(503))
    async with Fetcher() as fetcher:
        crawl = await crawl_site(BASE, fetcher, PATHS, now=NOW)
    assert crawl.error == "robots" and not crawl.pages
    assert [c.request.url.path for c in router.calls] == ["/robots.txt"]


async def test_robots_404_allows_everything(router: respx.MockRouter) -> None:
    mock_zeka(router, robots=httpx.Response(404))
    async with Fetcher() as fetcher:
        crawl = await crawl_site(BASE, fetcher, PATHS, now=NOW)
    assert crawl.ok
    assert any(c.request.url.path == "/sitemap.xml" for c in router.calls)


async def test_https_connect_failure_retries_over_http(router: respx.MockRouter) -> None:
    router.get("https://stari-sajt.rs/robots.txt").respond(404)
    router.get("https://stari-sajt.rs/").mock(side_effect=httpx.ConnectError("tls"))
    router.get("http://stari-sajt.rs/robots.txt").respond(404)
    router.get("http://stari-sajt.rs/").respond(
        200, html="<h1>Rođendaonica</h1><p>" + "Tekst. " * 100 + "</p>"
    )
    router.get("http://stari-sajt.rs/sitemap.xml").respond(404)
    async with Fetcher() as fetcher:
        crawl = await crawl_site("stari-sajt.rs", fetcher, PATHS, now=NOW)
    assert crawl.ok
    assert crawl.pages[0].final_url == "http://stari-sajt.rs/"
    assert crawl.pages[0].url_canonical == "https://stari-sajt.rs/"


async def test_website_redirecting_to_instagram(router: respx.MockRouter) -> None:
    router.get("https://balon.rs/robots.txt").respond(404)
    router.get("https://balon.rs/").respond(301, headers={"location": "https://www.instagram.com/balon.ns/"})
    router.get("https://www.instagram.com/robots.txt").respond(404)
    router.get("https://www.instagram.com/balon.ns/").respond(200, html="<p>login</p>")
    async with Fetcher() as fetcher:
        crawl = await crawl_site("https://balon.rs", fetcher, PATHS, now=NOW)
    assert crawl.error == "redirect_social"
    assert [(s.platform, s.handle) for s in crawl.socials] == [("instagram", "balon.ns")]


async def test_social_url_as_website_is_not_crawled(router: respx.MockRouter) -> None:
    async with Fetcher() as fetcher:
        crawl = await crawl_site("https://www.instagram.com/igraonica.zeka/", fetcher, PATHS, now=NOW)
    assert crawl.error == "not_a_website"
    assert [(s.platform, s.handle) for s in crawl.socials] == [("instagram", "igraonica.zeka")]
    assert not router.calls


async def test_timeouts_and_non_html_are_errors_not_exceptions(router: respx.MockRouter) -> None:
    router.get("https://spori.rs/robots.txt").respond(404)
    router.get("https://spori.rs/").mock(side_effect=httpx.ReadTimeout("slow"))
    router.get("https://pdf.rs/robots.txt").respond(404)
    router.get("https://pdf.rs/").respond(
        200, content=b"%PDF-1.4", headers={"content-type": "application/pdf"}
    )
    async with Fetcher() as fetcher:
        slow = await crawl_site("https://spori.rs", fetcher, PATHS, now=NOW)
        pdf = await crawl_site("https://pdf.rs", fetcher, PATHS, now=NOW)
    assert slow.error == "timeout"
    assert pdf.error == "not_html"


async def test_per_host_concurrency_is_capped(router: respx.MockRouter) -> None:
    active = peak = 0

    async def slow_page(request: httpx.Request) -> httpx.Response:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.02)
        active -= 1
        return httpx.Response(200, html="<p>ok</p>")

    router.get("https://a.rs/robots.txt").respond(404)
    router.get(url__regex=r"https://a\.rs/p\d+").mock(side_effect=slow_page)
    async with Fetcher(per_host=2) as fetcher:
        results = await asyncio.gather(*(fetcher.fetch(f"https://a.rs/p{i}") for i in range(6)))
    assert all(r.ok for r in results)
    assert peak == 2


async def test_large_bodies_are_truncated(router: respx.MockRouter) -> None:
    router.get("https://big.rs/robots.txt").respond(404)
    router.get("https://big.rs/").respond(200, html="<p>" + "x" * 5000 + "</p>")
    async with Fetcher(max_bytes=1000) as fetcher:
        res = await fetcher.fetch("https://big.rs/")
    assert res.ok and res.truncated and len(res.text) <= 1000
