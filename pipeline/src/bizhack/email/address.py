"""Address helpers: split an email, convert IDN domains to punycode, validate against the PSL."""

from __future__ import annotations

from functools import cache

import idna
import regex
import tldextract

_LABEL_RE = regex.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


@cache
def _extractor() -> tldextract.TLDExtract:
    # Bundled PSL snapshot only: no network fetch, no cache writes.
    return tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


def to_ascii_domain(domain: str) -> str | None:
    """Lower-case punycode form of a domain ('музеј.срб' -> 'xn--e1ado2a4h.xn--90a3ac'); None if invalid."""
    host = domain.strip().rstrip(".").lower()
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
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not all(_LABEL_RE.match(lb) for lb in labels):
        return None
    return host


def registered_domain(ascii_domain: str) -> str:
    """Registrable domain under a public suffix ('mail.yahoo.co.uk' -> 'yahoo.co.uk'); '' if none."""
    return _extractor()(ascii_domain).top_domain_under_public_suffix


def domain_label(ascii_domain: str) -> str:
    """The label left of the public suffix ('gmx.de' -> 'gmx'); '' if none."""
    return _extractor()(ascii_domain).domain


def is_valid_domain(ascii_domain: str) -> bool:
    """True when the (punycode) domain has a known public suffix and a registrable label."""
    ext = _extractor()(ascii_domain)
    return bool(ext.suffix and ext.domain)


def split_email(email: str) -> tuple[str, str]:
    """('Local', 'domain') split on the last '@'; raises ValueError when there is no '@'."""
    local, sep, domain = email.strip().rpartition("@")
    if not sep or not local or not domain:
        raise ValueError(f"not an email address: {email!r}")
    return local, domain
