"""MX lookups via dnspython's async resolver (punycode domains, in-process TTL cache)."""

from __future__ import annotations

import time
from collections.abc import Iterable
from functools import cache
from typing import Any, NamedTuple, Protocol

import dns.asyncresolver
import dns.exception
import dns.name
import dns.resolver

from bizhack.email.address import to_ascii_domain

CACHE_TTL_S = 6 * 3600.0

# MX host suffix -> mail provider (stored as domain_fact.mx_provider).
_PROVIDERS: dict[str, str] = {
    "google.com": "google", "googlemail.com": "google", "outlook.com": "microsoft",
    "hotmail.com": "microsoft", "zoho.com": "zoho", "zoho.eu": "zoho", "yandex.net": "yandex",
    "yandex.ru": "yandex", "mail.ru": "mailru", "protonmail.ch": "proton", "proton.me": "proton",
    "icloud.com": "icloud", "mimecast.com": "mimecast", "carnet.hr": "carnet",
    # yahoo.com/yahoo.ro MX hosts (mta5.am0.yahoodns.net); Yahoo dominates RO public-sector mail.
    "yahoodns.net": "yahoo",
}  # fmt: skip


class MxInfo(NamedTuple):
    domain: str  # punycode
    hosts: tuple[str, ...]  # by preference; empty = no usable MX (NXDOMAIN, no MX, null MX)
    provider: str | None  # see _PROVIDERS; 'other' for unknown hosts, None without MX


class MxLookupError(Exception):
    """DNS failed transiently (timeout, no reachable nameserver); the result is not cached."""


class Resolver(Protocol):
    async def resolve(self, qname: str, rdtype: str = ..., **kwargs: Any) -> Iterable[Any]: ...


_cache: dict[str, tuple[float, MxInfo]] = {}


def clear_mx_cache() -> None:
    _cache.clear()


def mx_provider(hosts: Iterable[str]) -> str | None:
    """Mail provider for a list of MX hosts (first recognised host wins)."""
    seen = list(hosts)
    for host in seen:
        for suffix, provider in _PROVIDERS.items():
            if host == suffix or host.endswith("." + suffix):
                return provider
    return "other" if seen else None


@cache
def _resolver() -> Resolver:
    return dns.asyncresolver.Resolver()  # reads /etc/resolv.conf, so built lazily


async def lookup_mx(domain: str, *, resolver: Resolver | None = None, ttl_s: float = CACHE_TTL_S) -> MxInfo:
    """MX hosts for a domain (IDN converted to punycode). Raises MxLookupError on transient DNS errors."""
    host = to_ascii_domain(domain)
    if host is None:
        return MxInfo(domain, (), None)
    now = time.monotonic()
    hit = _cache.get(host)
    if hit and hit[0] > now:
        return hit[1]
    try:
        answer = await (resolver or _resolver()).resolve(host, "MX")
        records = sorted(answer, key=lambda r: r.preference)
        hosts = tuple(h for h in (str(r.exchange).rstrip(".").lower() for r in records) if h)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.YXDOMAIN, dns.name.EmptyLabel):
        hosts = ()
    except (dns.resolver.NoNameservers, dns.exception.Timeout) as exc:
        raise MxLookupError(f"MX lookup failed for {host}: {type(exc).__name__}") from exc
    info = MxInfo(host, hosts, mx_provider(hosts))
    _cache[host] = (now + ttl_s, info)
    return info


async def has_mx(domain: str, *, resolver: Resolver | None = None) -> bool:
    """True when the domain publishes at least one usable MX record (a null MX '.' does not count)."""
    return bool((await lookup_mx(domain, resolver=resolver)).hosts)
