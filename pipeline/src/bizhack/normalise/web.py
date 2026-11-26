"""URL helpers: site keys (merge keys for org websites), URL classification and social handles."""

from __future__ import annotations

import re
from functools import cache
from typing import Literal, NamedTuple
from urllib.parse import parse_qs, unquote, urlsplit

import idna
import tldextract

UrlKind = Literal["website", "facebook", "instagram", "tiktok", "youtube", "linkedin", "linktree", "other"]
SocialKind = Literal["profile", "group", "event", "content"]

# Hosts whose tenants live on subdomains: the full host (not the registrable domain) is the key.
# An entry may sit below the registrable domain (edu.mon.bg under mon.bg): any host equal to or
# ending in '.<entry>' is keyed on its full host.
SHARED_HOSTS: frozenset[str] = frozenset(
    {
        # Balkan school / academic / government networks
        "skole.hr", "carnet.hr", "gov.hr", "arnes.si", "rs.ba", "rks-gov.net",
        # Greece: every public school is <unit>.<area>.sch.gr; public-sector shared domains; ISP homes
        "sch.gr", "syzefxis.gov.gr", "kep.gov.gr", "moj.gov.gr", "forthnet.gr", "otenet.gr",
        # Bulgaria: the Ministry of Education's shared school domain; blog.bg tenant blogs
        "edu.mon.bg", "blog.bg",
        # Romania: county school inspectorate (ISJ) domains shared by every school in the county
        "edu.ro", "isjalba.ro", "isjolt.ro", "isjbuzau.ro", "isjneamt.ro", "eduhr.ro", "scolidb.ro",
        "ismb.ro",
        # site builders and free hosting
        "wixsite.com", "wix.com", "editorx.io", "weebly.com", "wordpress.com", "blogspot.com",
        "business.site", "github.io", "jimdofree.com", "jimdo.com", "jimdosite.com", "site123.me",
        "netlify.app", "vercel.app", "pages.dev", "web.app", "firebaseapp.com", "squarespace.com",
        "webflow.io", "tilda.ws", "godaddysites.com", "mystrikingly.com", "strikingly.com",
        "000webhostapp.com", "webador.com", "carrd.co",
    }
)  # fmt: skip
# Builders with many country TLDs (webnode.rs, webnode.hr, mozello.com, blogspot.*): matched on the label.
SHARED_LABELS: frozenset[str] = frozenset({"webnode", "mozello", "blogspot"})
# Hosts whose tenants live under the first path segment(s), like sites.google.com/view/<name>:
# blogs.sch.gr/<school> (Greek schools' WordPress multisite), users.sch.gr/<teacher>.
PATH_TENANT_HOSTS: dict[str, int] = {"blogs.sch.gr": 1, "users.sch.gr": 1}

_SOCIAL_DOMAINS: dict[str, UrlKind] = {
    "facebook.com": "facebook", "fb.com": "facebook", "fb.me": "facebook", "fb.watch": "facebook",
    "instagram.com": "instagram", "instagr.am": "instagram",
    "tiktok.com": "tiktok",
    "youtube.com": "youtube", "youtu.be": "youtube",
    "linkedin.com": "linkedin", "lnkd.in": "linkedin",
    "linktr.ee": "linktree",
}  # fmt: skip
# Not an org's own site and not one of the tracked platforms.
_OTHER_DOMAINS = frozenset(
    {
        "twitter.com", "x.com", "t.co", "t.me", "telegram.me", "wa.me", "whatsapp.com", "viber.com",
        "threads.net", "booking.com", "wikipedia.org", "wikimedia.org", "goo.gl", "bit.ly",
        "forms.gle", "messenger.com", "apple.com", "tinyurl.com", "ow.ly",
    }
)  # fmt: skip
_OTHER_LABELS = frozenset({"tripadvisor", "pinterest"})
_OTHER_GOOGLE_HOSTS = frozenset({"maps.google.com", "play.google.com", "docs.google.com", "drive.google.com"})

_NON_WEB_SCHEME_RE = re.compile(
    r"^(mailto|tel|sms|javascript|data|ftp|file|viber|whatsapp|skype|callto|fb|intent|geo):", re.I
)
_WWW_RE = re.compile(r"^www\d*\.")
_HOST_RE = re.compile(r"^[a-z0-9_.-]+$")
_TRAILING_ID_RE = re.compile(r"(?:^|-)(\d{6,})$")

_FB_RESERVED = frozenset(
    {
        "sharer", "sharer.php", "share", "share.php", "plugins", "dialog", "hashtag", "watch", "reel",
        "reels", "stories", "story.php", "permalink.php", "photo.php", "photo", "photos", "video.php",
        "videos", "login", "login.php", "help", "policies", "privacy", "legal", "marketplace", "gaming",
        "notes", "media", "l.php", "tr", "home.php", "search", "ads", "business", "settings", "careers",
        "fundraisers", "messages", "notifications", "friends", "bookmarks", "live", "places", "directory",
        "public", "terms", "games", "pay", "events", "groups", "pages", "people", "p", "pg", "profile.php"
    }
)  # fmt: skip
_IG_RESERVED = frozenset(
    {
        "p", "reel", "reels", "tv", "stories", "explore", "accounts", "direct", "about", "developer",
        "legal", "web", "challenge", "s", "privacy", "emails", "session"
    }
)  # fmt: skip
_YT_RESERVED = frozenset(
    {
        "watch", "shorts", "embed", "playlist", "results", "feed", "live", "hashtag", "redirect",
        "attribution_link", "t", "v", "premium", "channel", "c", "user"
    }
)  # fmt: skip
_IG_HANDLE_RE = re.compile(r"^[a-z0-9._]{1,30}$")
_LI_NAMESPACES = frozenset({"company", "school", "showcase", "in"})


class SocialRef(NamedTuple):
    platform: UrlKind
    kind: SocialKind
    handle: str | None


class _Url(NamedTuple):
    host: str  # lower-case, punycode, www. stripped
    registered: str  # registrable domain ('' for IPv4 / hosts without a public suffix)
    domain_label: str
    path: str
    query: str
    fragment: str
    is_ip: bool


@cache
def _extractor() -> tldextract.TLDExtract:
    # Bundled PSL snapshot only: no network fetch, no cache writes.
    return tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


def _to_ascii_host(host: str) -> str | None:
    host = host.strip().rstrip(".").lower()
    if not host:
        return None
    if not host.isascii():
        try:
            host = idna.encode(host, uts46=True).decode("ascii")
        except idna.IDNAError:
            try:
                host = host.encode("idna").decode("ascii")
            except UnicodeError:
                return None
    return host if _HOST_RE.match(host) else None


def _parse(url: str) -> _Url | None:
    raw = (url or "").strip()
    if not raw or _NON_WEB_SCHEME_RE.match(raw):
        return None
    if raw.startswith("//"):
        raw = "http:" + raw
    elif "://" not in raw:
        raw = "http://" + raw
    try:
        parts = urlsplit(raw)
        hostname = parts.hostname
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not hostname:
        return None
    host = _to_ascii_host(hostname)
    if host is None:
        return None
    host = _WWW_RE.sub("", host)
    ext = _extractor()(host)
    is_ip = bool(ext.ipv4)  # IPv6 literals are rejected by _HOST_RE
    return _Url(
        host, ext.top_domain_under_public_suffix, ext.domain, parts.path, parts.query, parts.fragment, is_ip
    )


def _classify(u: _Url) -> UrlKind:
    if u.is_ip:
        return "website"
    if not u.registered:
        return "other"
    if u.registered in _SOCIAL_DOMAINS:
        return _SOCIAL_DOMAINS[u.registered]
    if u.registered in _OTHER_DOMAINS or u.domain_label in _OTHER_LABELS:
        return "other"
    if u.domain_label == "google" and (u.host in _OTHER_GOOGLE_HOSTS or u.path.startswith("/maps")):
        return "other"
    return "website"


def classify_url(url: str) -> UrlKind:
    """'website' for an org's own (or builder-hosted) site; social platforms by name; else 'other'."""
    u = _parse(url)
    return _classify(u) if u else "other"


def _google_sites_key(path: str) -> str:
    segs = [unquote(s).lower() for s in path.split("/") if s]
    take = 3 if segs[:1] == ["a"] else 2 if segs[:1] in (["view"], ["site"]) else 1
    return "/".join(["sites.google.com", *segs[:take]])


def _path_tenant_key(host: str, path: str, depth: int) -> str:
    segs = [unquote(s).lower() for s in path.split("/") if s][:depth]
    return "/".join([host, *segs])


def is_shared_host(host: str) -> bool:
    """True when host is, or is a subdomain of, a SHARED_HOSTS entry ('x.edu.mon.bg', 'a.sch.gr')."""
    labels = host.lower().rstrip(".").split(".")
    return any(".".join(labels[i:]) in SHARED_HOSTS for i in range(len(labels) - 1))


def site_key(url: str) -> str | None:
    """Merge key for an org website: the registrable domain (lower-case punycode, www. dropped).

    Shared hosts (skole.hr, sch.gr, edu.mon.bg, ISJ county domains, wixsite.com, webnode.*, ...)
    return the full host so two schools on os-a.skole.hr / os-b.skole.hr (or
    dim-x.att.sch.gr / nip-y.thess.sch.gr) never collide; sites.google.com and blogs.sch.gr return
    host + tenant path ('sites.google.com/view/<name>', 'blogs.sch.gr/<school>'). None for
    social/other URLs and unparseable input.
    """
    u = _parse(url)
    if u is None or _classify(u) != "website":
        return None
    if u.is_ip:
        return u.host
    if u.host == "sites.google.com":
        return _google_sites_key(u.path)
    if u.host in PATH_TENANT_HOSTS:
        return _path_tenant_key(u.host, u.path, PATH_TENANT_HOSTS[u.host])
    if u.registered in SHARED_HOSTS or u.domain_label in SHARED_LABELS or is_shared_host(u.host):
        return u.host
    return u.registered


def _segments(u: _Url) -> list[str]:
    path = u.path
    if path.strip("/") == "" and u.fragment.startswith("!/"):  # legacy facebook.com/#!/handle
        path = u.fragment[1:]
    return [unquote(s) for s in path.split("/") if s]


def _trailing_id(seg: str) -> str | None:
    m = _TRAILING_ID_RE.search(seg)
    return m.group(1) if m else None


def _facebook(segs: list[str], query: str) -> SocialRef:
    first = segs[0].lower()
    rest = segs[1:]
    if first == "profile.php":
        ids = parse_qs(query).get("id", [""])
        return SocialRef("facebook", "profile", ids[0] if ids[0].isdigit() else None)
    if first in ("pages", "people", "p"):
        ids = [i for i in (_trailing_id(s) for s in reversed(rest)) if i]
        return SocialRef("facebook", "profile" if ids else "content", ids[0] if ids else None)
    if first == "pg" and rest:
        return SocialRef("facebook", "profile", rest[0].lower())
    if first == "groups":
        return SocialRef("facebook", "group", rest[0].lower() if rest else None)
    if first == "events":
        return SocialRef("facebook", "event", rest[0] if rest and rest[0].isdigit() else None)
    if first in _FB_RESERVED:
        return SocialRef("facebook", "content", None)
    return SocialRef("facebook", "profile", _trailing_id(first) or first)


def _youtube(segs: list[str]) -> SocialRef:
    first = segs[0]
    if first.startswith("@") and len(first) > 1:
        return SocialRef("youtube", "profile", first.lower())
    if first.lower() == "channel" and len(segs) > 1:
        return SocialRef("youtube", "profile", f"channel/{segs[1]}")
    if first.lower() in ("c", "user") and len(segs) > 1:
        return SocialRef("youtube", "profile", f"{first.lower()}/{segs[1].lower()}")
    if first.lower() in _YT_RESERVED:
        return SocialRef("youtube", "content", None)
    return SocialRef("youtube", "profile", f"c/{first.lower()}")  # legacy youtube.com/<custom-name>


def parse_social(url: str) -> SocialRef | None:
    """Platform, link kind and normalised handle for a social URL; None for non-social URLs.

    kind='profile' carries the page/account handle (lower-cased; numeric id for
    profile.php?id=, /pages/<name>/<id>, /p/<name>-<id>); 'group' / 'event' carry the group slug or
    event id; 'content' (posts, reels, stories, sharer, hashtags, ...) has no handle.
    YouTube handles are namespaced ('@name', 'channel/<id>', 'c/<name>', 'user/<name>') and
    LinkedIn ones too ('company/<slug>', 'school/<slug>', 'showcase/<slug>', 'in/<slug>').
    """
    u = _parse(url)
    if u is None:
        return None
    platform = _classify(u)
    if platform in ("website", "other"):
        return None
    segs = _segments(u)
    if platform == "youtube" and u.registered == "youtu.be":
        return SocialRef(platform, "content", None)
    if not segs:
        return SocialRef(platform, "content", None)
    first = segs[0].lower()
    if platform == "facebook":
        if u.registered == "fb.watch":
            return SocialRef(platform, "content", None)
        return _facebook(segs, u.query)
    if platform == "instagram":
        ok = first not in _IG_RESERVED and _IG_HANDLE_RE.match(first)
        return SocialRef(platform, "profile", first) if ok else SocialRef(platform, "content", None)
    if platform == "tiktok":
        ok = first.startswith("@") and len(first) > 1
        return SocialRef(platform, "profile", first[1:]) if ok else SocialRef(platform, "content", None)
    if platform == "youtube":
        return _youtube(segs)
    if platform == "linkedin":
        if first in _LI_NAMESPACES and len(segs) > 1 and u.registered != "lnkd.in":
            return SocialRef(platform, "profile", f"{first}/{segs[1].lower()}")
        return SocialRef(platform, "content", None)
    return SocialRef(platform, "profile", first)  # linktree


def social_handle(url: str) -> str | None:
    """Normalised profile handle for a social URL, or None for non-profile links (posts, groups, ...)."""
    ref = parse_social(url)
    return ref.handle if ref and ref.kind == "profile" else None
