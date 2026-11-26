"""Polite HTTP fetching for the crawl (S5): honest UA, robots.txt, per-host concurrency, size caps.

robots.txt follows RFC 9309: 2xx is parsed, 4xx means "no rules" (allow all), 5xx or an
unreachable host means "disallow all". It is fetched once per origin and cached for the Fetcher's
lifetime; it does not count against the per-org request budget (that is enforced by crawl_site).
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

DEFAULT_USER_AGENT = "BizHackBot/0.1 (+contact)"
ROBOTS_AGENT = "BizHackBot"
DEFAULT_TIMEOUT_S = 10.0
DEFAULT_PER_HOST = 2
DEFAULT_MAX_BYTES = 3_000_000
HTML_ACCEPT = "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5"
XML_ACCEPT = "application/xml,text/xml;q=0.9,*/*;q=0.5"
ACCEPT_LANGUAGE = "sr,hr;q=0.9,bs;q=0.8,en;q=0.7"

_HTML_TYPES = ("text/html", "application/xhtml+xml")
_XML_TYPES = ("application/xml", "text/xml", "application/rss+xml", "application/atom+xml", "text/plain")
_META_CHARSET_RE = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:-]+)""", re.I)


@dataclass(frozen=True, slots=True)
class FetchResult:
    url: str
    final_url: str
    status: int | None
    content_type: str = ""
    text: str = ""
    error: str | None = None  # timeout | connect | redirects | not_html | robots | too_large | http | <exc>
    elapsed_ms: int = 0
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and self.status is not None and 200 <= self.status < 300


@dataclass
class RobotRules:
    parser: RobotFileParser | None = None
    allow_all: bool = False
    disallow_all: bool = False
    sitemaps: list[str] = field(default_factory=list)

    def can_fetch(self, url: str, agent: str = ROBOTS_AGENT) -> bool:
        if self.disallow_all:
            return False
        if self.allow_all or self.parser is None:
            return True
        return self.parser.can_fetch(agent, url)


def parse_robots(text: str) -> RobotRules:
    rp = RobotFileParser()
    rp.parse(text.splitlines())
    sitemaps = [s.strip() for s in (rp.site_maps() or []) if s.strip().startswith(("http://", "https://"))]
    return RobotRules(parser=rp, sitemaps=sitemaps)


def origin(url: str) -> str:
    p = urlsplit(url)
    return f"{(p.scheme or 'http').lower()}://{(p.netloc or '').lower()}"


def decode_body(content: bytes, header_charset: str | None) -> str:
    """Header charset, else <meta charset>, else UTF-8, else windows-1250 (common on RS/HR sites)."""
    for cs in (header_charset, _meta_charset(content)):
        if cs:
            try:
                return content.decode(cs, errors="replace")
            except LookupError:
                continue
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("cp1250", errors="replace")


def _meta_charset(content: bytes) -> str | None:
    m = _META_CHARSET_RE.search(content[:4096])
    return m.group(1).decode("ascii", "ignore") if m else None


def _error_class(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.ConnectError):
        return "connect"
    if isinstance(exc, httpx.TooManyRedirects):
        return "redirects"
    if isinstance(exc, httpx.HTTPError):
        return type(exc).__name__.lower()
    return type(exc).__name__


class Fetcher:
    """Shared across a crawl batch so robots.txt and per-host limits apply across orgs."""

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        per_host: int = DEFAULT_PER_HOST,
        max_bytes: int = DEFAULT_MAX_BYTES,
        respect_robots: bool = True,
    ) -> None:
        self._own_client = client is None
        self._client = client or httpx.AsyncClient(
            follow_redirects=True, max_redirects=5, timeout=httpx.Timeout(timeout_s)
        )
        self._timeout = httpx.Timeout(timeout_s)
        self._headers = {"User-Agent": user_agent, "Accept-Language": ACCEPT_LANGUAGE}
        self._per_host = per_host
        self._max_bytes = max_bytes
        self._respect_robots = respect_robots
        self._hosts: dict[str, asyncio.Semaphore] = {}
        self._robots: dict[str, RobotRules] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self.requests = 0  # total HTTP requests issued (incl. robots.txt)

    async def __aenter__(self) -> Fetcher:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._own_client:
            await self._client.aclose()

    def _host_sem(self, url: str) -> asyncio.Semaphore:
        host = (urlsplit(url).hostname or "").lower()
        host = host[4:] if host.startswith("www.") else host
        sem = self._hosts.get(host)
        if sem is None:
            sem = self._hosts[host] = asyncio.Semaphore(self._per_host)
        return sem

    async def robots(self, url: str) -> RobotRules:
        if not self._respect_robots:
            return RobotRules(allow_all=True)
        key = origin(url)
        if key in self._robots:
            return self._robots[key]
        lock = self._robots_locks.setdefault(key, asyncio.Lock())
        async with lock:
            if key not in self._robots:
                self._robots[key] = await self._fetch_robots(key)
        return self._robots[key]

    async def _fetch_robots(self, base: str) -> RobotRules:
        res = await self._get(f"{base}/robots.txt", accept="text/plain,*/*;q=0.5", kinds=None)
        if res.error in ("timeout", "connect") or res.status is None or res.status >= 500:
            return RobotRules(disallow_all=True)
        if res.status >= 400:
            return RobotRules(allow_all=True)
        return parse_robots(res.text) if res.ok else RobotRules(allow_all=True)

    async def allowed(self, url: str) -> bool:
        return (await self.robots(url)).can_fetch(url)

    async def fetch(self, url: str, *, xml: bool = False, check_robots: bool = True) -> FetchResult:
        """GET a page (HTML) or a sitemap (`xml=True`); robots-checked unless told otherwise."""
        if check_robots and not await self.allowed(url):
            return FetchResult(url=url, final_url=url, status=None, error="robots")
        if xml:
            return await self._get(url, accept=XML_ACCEPT, kinds=(*_XML_TYPES, *_HTML_TYPES))
        return await self._get(url, accept=HTML_ACCEPT, kinds=_HTML_TYPES)

    async def _get(self, url: str, *, accept: str, kinds: tuple[str, ...] | None) -> FetchResult:
        started = time.perf_counter()
        headers = {**self._headers, "Accept": accept}
        async with self._host_sem(url):
            self.requests += 1
            try:
                async with self._client.stream(
                    "GET", url, headers=headers, timeout=self._timeout, follow_redirects=True
                ) as resp:
                    final = str(resp.url)
                    ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                    if kinds is not None and ctype and not ctype.startswith(kinds):
                        return FetchResult(url, final, resp.status_code, ctype, error="not_html",
                                           elapsed_ms=_ms(started))  # fmt: skip
                    chunks: list[bytes] = []
                    size = 0
                    truncated = False
                    async for chunk in resp.aiter_bytes():
                        chunks.append(chunk)
                        size += len(chunk)
                        if size > self._max_bytes:
                            truncated = True
                            break
                    body = decode_body(b"".join(chunks)[: self._max_bytes], resp.charset_encoding)
                    error = None if resp.status_code < 400 else "http"
                    return FetchResult(
                        url, final, resp.status_code, ctype, body, error, _ms(started), truncated
                    )
            except Exception as exc:  # network failures are data here, never crashes
                return FetchResult(url, url, None, error=_error_class(exc), elapsed_ms=_ms(started))


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
