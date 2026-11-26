"""Sitemap parsing (S5): <urlset> locs with lastmod, and <sitemapindex> children.

Regex-based on purpose: sitemaps in the wild are often malformed, namespaced differently or
served as text/html, and a regex never expands XML entities (no billion-laughs exposure).
"""

from __future__ import annotations

import html
import re

from pydantic import BaseModel, ConfigDict, Field

MAX_SITEMAP_URLS = 5000

_URL_BLOCK_RE = re.compile(r"<(?:\w+:)?url\b[^>]*>(.*?)</(?:\w+:)?url\s*>", re.S | re.I)
_SITEMAP_BLOCK_RE = re.compile(r"<(?:\w+:)?sitemap\b[^>]*>(.*?)</(?:\w+:)?sitemap\s*>", re.S | re.I)
_LOC_RE = re.compile(
    r"<(?:\w+:)?loc\b[^>]*>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</(?:\w+:)?loc\s*>", re.S | re.I
)
_LASTMOD_RE = re.compile(r"<(?:\w+:)?lastmod\b[^>]*>\s*(.*?)\s*</(?:\w+:)?lastmod\s*>", re.S | re.I)
# Child sitemaps worth one request: pages first; never media/taxonomy/product listings.
_CHILD_SKIP_RE = re.compile(r"(image|video|attachment|media|tag|categor|author|product|post_tag|news)", re.I)
_CHILD_PREFER = ("page", "stranic", "events", "event", "dogadj", "post", "sitemap-0", "sitemap1")


class Sitemap(BaseModel):
    model_config = ConfigDict(frozen=True)

    urls: list[tuple[str, str | None]] = Field(default_factory=list)  # (loc, lastmod)
    children: list[str] = Field(default_factory=list)

    @property
    def is_index(self) -> bool:
        return bool(self.children) and not self.urls


def _loc(block: str) -> str | None:
    m = _LOC_RE.search(block)
    if not m:
        return None
    loc = html.unescape(m.group(1).strip())
    return loc if loc.startswith(("http://", "https://")) else None


def parse_sitemap(text: str, *, limit: int = MAX_SITEMAP_URLS) -> Sitemap:
    """Parse a sitemap or sitemap index; anything unparseable yields an empty Sitemap."""
    text = text or ""
    urls: list[tuple[str, str | None]] = []
    for m in _URL_BLOCK_RE.finditer(text):
        loc = _loc(m.group(1))
        if loc is None:
            continue
        lm = _LASTMOD_RE.search(m.group(1))
        urls.append((loc, lm.group(1).strip() if lm else None))
        if len(urls) >= limit:
            break
    children = [loc for m in _SITEMAP_BLOCK_RE.finditer(text) if (loc := _loc(m.group(1)))]
    return Sitemap(urls=urls, children=list(dict.fromkeys(children)))


def pick_child_sitemap(children: list[str]) -> str | None:
    """The child sitemap most likely to list content pages (WordPress page-sitemap.xml first)."""
    usable = [c for c in children if not _CHILD_SKIP_RE.search(c.rsplit("/", 1)[-1])]
    for hint in _CHILD_PREFER:
        for child in usable:
            if hint in child.rsplit("/", 1)[-1].lower():
                return child
    return usable[0] if usable else None
