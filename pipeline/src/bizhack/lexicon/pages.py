"""URL scoring and page selection for the crawl (S5) from the path lexicon.

Paths are percent-decoded before matching (Cyrillic slugs such as /настани/), so they hit the
same transliterated keys as Latin slugs. Anchor text counts like the path.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, date, datetime
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from pydantic import BaseModel, ConfigDict

from bizhack.normalise.web import site_key

from .model import PageKind, PathLexicon

LastMod = datetime | date | str | None
Candidate = tuple[str, str | None, LastMod]

EXCLUDED_SCORE = -100.0
_LANG_SEG_RE = re.compile(r"^(?:[a-z]{2}(?:[-_][a-z]{2,4})?|lat|cir|cyr|latinica|cirilica|index\.\w+)$", re.I)


class UrlScore(BaseModel):
    model_config = ConfigDict(frozen=True)

    score: float
    kind: PageKind
    categories: list[str]


class ScoredPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    anchor: str
    lastmod: datetime | None
    score: float
    kind: PageKind
    categories: list[str]


def parse_lastmod(value: LastMod) -> datetime | None:
    """Sitemap lastmod (W3C datetime or date) -> aware datetime (naive = UTC); None if invalid."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    else:
        try:
            dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _segments(path: str) -> list[str]:
    return [s for s in path.split("/") if s]


def _excluded(path: str, paths: PathLexicon) -> bool:
    segs = _segments(path)
    if not segs or "." not in segs[-1]:
        return False
    ext = segs[-1].rsplit(".", 1)[1].lower()
    return ext in {e.lower().lstrip(".") for e in paths.exclude_extensions}


def score_url(
    url: str,
    anchor_text: str | None,
    paths: PathLexicon,
    *,
    lastmod: LastMod = None,
    now: datetime | None = None,
) -> UrlScore:
    """Sum of matched category weights (each once, path or anchor). Positive scores then lose
    `depth_penalty` per path segment beyond the first (language prefixes ignored) and gain up to
    `recency_weight` for a recent lastmod. Non-HTML extensions score EXCLUDED_SCORE."""
    path = unquote(urlsplit(url).path)
    if _excluded(path, paths):
        return UrlScore(score=EXCLUDED_SCORE, kind="other", categories=[])
    cats = sorted(paths.categories_in(path) | paths.categories_in(anchor_text or ""))
    score = sum(paths.categories[c].weight for c in cats)
    if score > 0:
        depth = sum(1 for s in _segments(path) if not _LANG_SEG_RE.match(s))
        score -= paths.depth_penalty * max(0, depth - 1)
        lm = parse_lastmod(lastmod)
        if lm is not None:
            age_days = max(0.0, ((now or datetime.now(UTC)) - lm).total_seconds() / 86400)
            score += paths.recency_weight * max(0.0, 1 - age_days / paths.recency_days)
    positive = [c for c in cats if paths.categories[c].weight > 0]
    kind: PageKind = (
        paths.categories[max(positive, key=lambda c: paths.categories[c].weight)].kind
        if positive
        else "other"
    )
    return UrlScore(score=round(score, 4), kind=kind, categories=cats)


def _canon(url: str) -> str:
    p = urlsplit(url)
    host = (p.hostname or "").lower().removeprefix("www.")
    path = p.path.rstrip("/") or "/"
    return f"{host}{path}" + (f"?{p.query}" if p.query else "")


def select_pages(
    home_url: str,
    candidates: Iterable[Candidate],
    paths: PathLexicon,
    max_pages: int = 5,
    *,
    now: datetime | None = None,
) -> list[ScoredPage]:
    """Rank same-site candidate pages (url, anchor, lastmod) and keep the best `max_pages`.

    The homepage itself is excluded (it is always fetched). Only positive scores qualify. The
    best page of each kind (events, contact, team, about) is taken first, then the rest by
    score; relative URLs are resolved against `home_url`. Returned in score order.
    """
    home_url = home_url.strip()
    if "://" not in home_url:
        home_url = "http://" + home_url.lstrip("/")
    home_key = site_key(home_url)
    if home_key is None or max_pages <= 0:
        return []
    home_canon = _canon(home_url)
    best: dict[str, ScoredPage] = {}
    for url, anchor, lastmod in candidates:
        absolute = urldefrag(urljoin(home_url, (url or "").strip())).url
        if site_key(absolute) != home_key:
            continue
        canon = _canon(absolute)
        if canon == home_canon:
            continue
        lm = parse_lastmod(lastmod)
        sc = score_url(absolute, anchor, paths, lastmod=lm, now=now)
        if sc.score <= 0:
            continue
        prev = best.get(canon)
        if prev is None or sc.score > prev.score:
            best[canon] = ScoredPage(
                url=absolute, anchor=(anchor or "").strip(), lastmod=lm, score=sc.score, kind=sc.kind,
                categories=sc.categories,
            )  # fmt: skip

    ranked = sorted(best.values(), key=lambda p: (-p.score, len(p.url), p.url))
    picked: list[ScoredPage] = []
    kinds: set[str] = set()
    for page in ranked:
        if page.kind not in kinds:
            kinds.add(page.kind)
            picked.append(page)
    picked = picked[:max_pages]
    for page in ranked:
        if len(picked) >= max_pages:
            break
        if page not in picked:
            picked.append(page)
    return sorted(picked, key=lambda p: (-p.score, len(p.url), p.url))
