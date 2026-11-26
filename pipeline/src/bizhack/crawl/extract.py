"""Page extraction (S5): one pass over a fetched HTML page.

Main text comes from trafilatura (markdown-ish: headings as '#' lines), with the visible body text
as the fallback for pages trafilatura finds too thin. selectolax supplies headings, links, mailto /
tel targets and JSON-LD blocks. Emails come from bizhack.email.extract_emails (on the raw HTML, so
mailto: and Cloudflare-protected addresses count), phones from normalise.find_phones plus tel:
links, socials from normalise.parse_social, registry IDs from normalise.find_registry_ids (checksum
validated). A page whose visible text is under RENDER_NEEDED_CHARS and that loads a JS app (script
src, an empty #root/#app/#__next mount) is flagged render_needed (no browser in the MVP).
"""

from __future__ import annotations

import hashlib
import json
import re
import warnings
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any
from urllib.parse import parse_qsl, unquote, urldefrag, urlencode, urljoin, urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field
from selectolax.lexbor import LexborHTMLParser

from bizhack.email import extract_emails
from bizhack.normalise import (
    detect_script,
    find_phones,
    find_registry_ids,
    parse_dates,
    parse_social,
    to_e164,
)

with warnings.catch_warnings():  # urllib3's optional-SOCKS DependencyWarning fires on import
    warnings.simplefilter("ignore")
    import trafilatura

EXTRACTOR_VERSION = "crawl-extract/2"
RENDER_NEEDED_CHARS = 500
MIN_MAIN_TEXT_CHARS = 200
MAX_HTML_CHARS = 2_000_000
MAX_LINKS = 400
MAX_DATES = 60
MAX_PHONES = 12
SOCIAL_PLATFORMS = frozenset({"facebook", "instagram", "linkedin", "tiktok", "youtube", "x"})

_DROP_TAGS = ["script", "style", "noscript", "template", "svg", "iframe", "object", "canvas"]
_WS_RE = re.compile(r"[^\S\n]+")
_NL_RE = re.compile(r"\n\s*\n\s*(?:\n\s*)+")
_TRACKING_RE = re.compile(
    r"^(?:utm_.*|fbclid|gclid|dclid|msclkid|yclid|igshid|mc_cid|mc_eid|_ga|_gl|ref)$", re.I
)
_HEADING_LINE_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_MD_ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~<])")
_SPA_RE = re.compile(
    r"<script[^>]+src=|id=[\"'](?:root|app|__next|__nuxt|svelte)[\"']|ng-app|data-reactroot", re.I
)
_NON_WEB_RE = re.compile(r"^(?:javascript|data|ftp|file|sms|viber|whatsapp|skype|callto|intent|geo):", re.I)


class SocialLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    platform: str
    handle: str
    url: str


class JsonLdEvent(BaseModel):
    """A schema.org Event (or subtype: ChildrensEvent, EducationEvent, ...) from JSON-LD."""

    model_config = ConfigDict(frozen=True)

    type: str
    name: str
    start_date: date | None = None
    end_date: date | None = None
    url: str | None = None
    location: str | None = None
    organizer: str | None = None
    description: str | None = None

    def render(self) -> str:
        """One line for the evidence bundle; quotes are verified against this text."""
        when = self.start_date.isoformat() if self.start_date else "undated"
        if self.end_date and self.end_date != self.start_date:
            when += f" to {self.end_date.isoformat()}"
        parts = [f"{when}: {self.name}"]
        if self.location:
            parts.append(f"@ {self.location}")
        if self.description:
            parts.append(f"- {self.description}")
        return " ".join(parts)


class PageExtract(BaseModel):
    """Everything S6-S10 need from one page. `text` is what gets stored and quoted."""

    model_config = ConfigDict(frozen=True)

    url: str
    title: str | None = None
    lang: str | None = None
    headings: list[str] = Field(default_factory=list)
    text: str = ""
    visible_len: int = 0
    links: list[tuple[str, str]] = Field(default_factory=list)  # (absolute url, anchor text)
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)  # E.164
    socials: list[SocialLink] = Field(default_factory=list)
    events: list[JsonLdEvent] = Field(default_factory=list)
    same_as: list[str] = Field(default_factory=list)
    registry_ids: list[tuple[str, str]] = Field(default_factory=list)  # (scheme, value)
    dates: list[date] = Field(default_factory=list)
    script: str | None = None  # Cyrl | Latn | Grek | mixed (None = no letters)
    render_needed: bool = False
    content_hash: str = ""

    @property
    def text_len(self) -> int:
        return len(self.text)


def canonical_url(url: str) -> str:
    """Identity form of a URL: https, lower-case host without www., no fragment, no tracking
    parameters, sorted query, no trailing slash (except the root)."""
    raw = (url or "").strip()
    if "://" not in raw:
        raw = "http://" + raw.lstrip("/")
    p = urlsplit(urldefrag(raw).url)
    host = (p.hostname or "").lower().rstrip(".")
    host = host[4:] if host.startswith("www.") else host
    try:
        port = p.port
    except ValueError:
        port = None
    netloc = host if port in (None, 80, 443) else f"{host}:{port}"
    path = re.sub(r"/{2,}", "/", p.path or "/")
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    query = urlencode(
        sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not _TRACKING_RE.match(k))
    )
    return urlunsplit(("https", netloc, path, query, ""))


def _collapse(text: str) -> str:
    lines = [_WS_RE.sub(" ", line).strip() for line in text.splitlines()]
    return _NL_RE.sub("\n\n", "\n".join(lines)).strip()


def _node_text(node: Any) -> str:
    return " ".join((node.text(separator=" ", strip=True) or "").split())


def _anchor(node: Any) -> str:
    text = _node_text(node)
    if text:
        return text
    for attr in ("aria-label", "title"):
        if value := (node.attributes.get(attr) or "").strip():
            return value
    for img in node.css("img"):
        if alt := (img.attributes.get("alt") or "").strip():
            return alt
    return ""


def _parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _types(node: Mapping[str, Any]) -> list[str]:
    raw = node.get("@type")
    values = raw if isinstance(raw, list) else [raw]
    return [v.rsplit("/", 1)[-1] for v in values if isinstance(v, str)]


def _flatten_jsonld(data: Any, out: list[dict[str, Any]], depth: int = 0) -> None:
    if depth > 6:
        return
    if isinstance(data, list):
        for item in data:
            _flatten_jsonld(item, out, depth + 1)
    elif isinstance(data, dict):
        if "@graph" in data:
            _flatten_jsonld(data["@graph"], out, depth + 1)
        if "@type" in data:
            out.append(data)
        for key in ("subEvent", "event", "events", "itemListElement", "item"):
            if key in data:
                _flatten_jsonld(data[key], out, depth + 1)


def parse_jsonld_blocks(blocks: Iterable[str]) -> list[dict[str, Any]]:
    """JSON-LD nodes (flattened @graph / lists / nested events); invalid blocks are skipped."""
    nodes: list[dict[str, Any]] = []
    for block in blocks:
        raw = (block or "").strip()
        if not raw:
            continue
        raw = re.sub(r"^\s*<!--|-->\s*$", "", raw)
        try:
            data = json.loads(raw, strict=False)
        except ValueError:
            continue
        _flatten_jsonld(data, nodes)
    return nodes


def _name_of(value: Any) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("name")
    return " ".join(value.split())[:200] if isinstance(value, str) and value.strip() else None


def jsonld_events(nodes: Iterable[Mapping[str, Any]]) -> list[JsonLdEvent]:
    out: list[JsonLdEvent] = []
    seen: set[tuple[str, date | None]] = set()
    for node in nodes:
        types = [t for t in _types(node) if t == "Event" or t.endswith("Event")]
        name = _name_of(node.get("name"))
        if not types or not name:
            continue
        start = _parse_iso_date(node.get("startDate"))
        if (name, start) in seen:
            continue
        seen.add((name, start))
        desc = node.get("description")
        desc = " ".join(desc.split())[:300] if isinstance(desc, str) and desc.strip() else None
        url = node.get("url") if isinstance(node.get("url"), str) else None
        out.append(
            JsonLdEvent(
                type=types[0],
                name=name,
                start_date=start,
                end_date=_parse_iso_date(node.get("endDate")),
                url=url,
                location=_name_of(node.get("location")),
                organizer=_name_of(node.get("organizer")),
                description=desc,
            )  # fmt: skip
        )
    return out


def jsonld_same_as(nodes: Iterable[Mapping[str, Any]]) -> list[str]:
    out: list[str] = []
    for node in nodes:
        value = node.get("sameAs")
        for v in value if isinstance(value, list) else [value]:
            if isinstance(v, str) and v.strip().startswith(("http://", "https://")):
                out.append(v.strip())
    return list(dict.fromkeys(out))


def headings_from_markdown(text: str) -> list[str]:
    """'# Heading' lines of a stored page text (the stored blob carries headings this way)."""
    out = []
    for line in text.splitlines():
        m = _HEADING_LINE_RE.match(line)
        if m:
            out.append(m.group(1).strip())
    return out


_HEAD_META = (
    'meta[name="description"]',
    'meta[property="og:description"]',
    'meta[name="twitter:description"]',
    'meta[property="og:title"]',
)


def head_block(tree: LexborHTMLParser, title: str | None) -> str:
    """'# <title>' plus the meta / Open Graph descriptions, deduplicated: what a JS-only (SPA) page
    still says about itself without rendering, e.g. 'Rodjendaonica i igraonica u Novom Sadu.
    Proslave za decu uzrasta 1-9 godina.' Used as page text only when the page body is thin."""
    lines: list[str] = []
    seen: set[str] = set()
    for value in (title, *((n.attributes.get("content") or "") for q in _HEAD_META for n in tree.css(q))):
        line = " ".join((value or "").split())
        key = line.casefold()
        if len(line) < 3 or key in seen or any(key in k for k in seen):
            continue
        seen.add(key)
        lines.append(line)
    if not lines:
        return ""
    return "\n".join([f"# {lines[0]}" if title else lines[0], *lines[1:]])[:2000]


def main_text(html: str, url: str | None = None) -> str | None:
    """trafilatura main content as markdown (None when it finds nothing)."""
    try:
        text = trafilatura.extract(
            html, url=url, output_format="markdown", include_comments=False, include_tables=True,
            include_links=False, include_images=False, favor_recall=True, deduplicate=False,
        )  # fmt: skip
    except Exception:  # trafilatura raises assorted lxml errors on broken markup
        return None
    return _collapse(_MD_ESCAPE_RE.sub(r"\1", text)) if text else None


def socials_from_urls(urls: Iterable[str]) -> list[SocialLink]:
    out: dict[tuple[str, str], SocialLink] = {}
    for u in urls:
        ref = parse_social(u)
        if ref is None or ref.kind != "profile" or not ref.handle or ref.platform not in SOCIAL_PLATFORMS:
            continue
        out.setdefault(
            (ref.platform, ref.handle), SocialLink(platform=ref.platform, handle=ref.handle, url=u)
        )
    return list(out.values())


def extract_page(
    html: str, url: str, *, region: str | None = None, ref_date: date | None = None
) -> PageExtract:
    """Extract one page. `region` is the phone default region (country pack phone_region)."""
    html = (html or "")[:MAX_HTML_CHARS]
    tree = LexborHTMLParser(html)
    root = tree.css_first("html")
    lang: str | None = None
    if root is not None:
        lang = (root.attributes.get("lang") or "").strip().lower().split("-")[0] or None
    title_node = tree.css_first("title")
    title = (_node_text(title_node) or None) if title_node is not None else None

    nodes = parse_jsonld_blocks(n.text() for n in tree.css('script[type="application/ld+json"]'))
    events = jsonld_events(nodes)
    same_as = jsonld_same_as(nodes)

    links: list[tuple[str, str]] = []
    tel_phones: list[str] = []
    seen_links: set[str] = set()
    for a in tree.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        if href.lower().startswith("tel:"):
            if e164 := to_e164(unquote(href), region):
                tel_phones.append(e164)
            continue
        if href.lower().startswith("mailto:") or _NON_WEB_RE.match(href):
            continue
        absolute = urldefrag(urljoin(url, href)).url
        if not absolute.startswith(("http://", "https://")) or absolute in seen_links:
            continue
        seen_links.add(absolute)
        if len(links) < MAX_LINKS:
            links.append((absolute, _anchor(a)[:200]))

    headings = [h for h in (_node_text(n) for n in tree.css("h1, h2, h3")) if h][:40]

    tree.strip_tags(_DROP_TAGS)
    body = tree.body
    visible = _collapse(body.text(separator="\n", strip=True)) if body else ""

    text = main_text(html, url) or ""
    if len(text) < MIN_MAIN_TEXT_CHARS and len(visible) > len(text):
        text = visible
    if len(text) < MIN_MAIN_TEXT_CHARS and (head := head_block(tree, title)):
        # Thin or JS-only page: keep its title + meta description (often the only text it has).
        text = head if not text else f"{head}\n{text}"

    phones = list(dict.fromkeys([*tel_phones, *find_phones(visible, region)]))[:MAX_PHONES]
    registry = list(dict.fromkeys((m.kind, m.value) for m in find_registry_ids(visible)))
    script = detect_script(text[:5000])
    dates = parse_dates(text, ref_date or date.today())[:MAX_DATES] if text else []
    for ev in events:
        if ev.start_date and ev.start_date not in dates:
            dates.append(ev.start_date)

    return PageExtract(
        url=url,
        title=title,
        lang=lang,
        headings=headings,
        text=text,
        visible_len=len(visible),
        links=links,
        emails=extract_emails(html),
        phones=phones,
        socials=socials_from_urls([*(u for u, _ in links), *same_as]),
        events=events,
        same_as=same_as,
        registry_ids=registry,
        dates=dates,
        script=None if script == "none" else script,
        render_needed=len(visible) < RENDER_NEEDED_CHARS and bool(_SPA_RE.search(html)),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
