"""Classify an address as personal_work | role | org_freemail | personal_freemail."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal, NamedTuple

import regex

from bizhack.email.address import split_email, to_ascii_domain
from bizhack.email.extract import link_email_to_names
from bizhack.email.institutional import (
    is_official_mailbox,
    is_org_own_host,
    is_shared_institutional,
    shared_institution,
)
from bizhack.email.lexicons import (
    FREEMAIL_DOMAINS,
    FREEMAIL_LABELS,
    ROLE_LOCALPARTS,
    has_org_token,
    is_freemail_domain,
    is_role_localpart,
    local_tokens,
)
from bizhack.normalise.text import Lang, normalise_for_match

__all__ = [
    "FREEMAIL_DOMAINS",
    "FREEMAIL_LABELS",
    "ROLE_LOCALPARTS",
    "EmailClass",
    "EmailClassification",
    "classify_email",
    "domain_matches_org",
    "is_freemail_domain",
    "is_role_localpart",
    "is_shared_institutional",
]

EmailClass = Literal["personal_work", "role", "org_freemail", "personal_freemail"]

_NAME_TOKEN_RE = regex.compile(r"^[a-z]{2,}$")
_LOCAL_SEP_RE = regex.compile(r"[._-]")


class EmailClassification(NamedTuple):
    email_class: EmailClass
    is_freemail: bool
    domain_matches_org: bool  # False when no org_site_key was given
    is_role: bool
    person: str | None  # the linked name from person_names, if any
    is_shared_institutional: bool = False  # edu.mon.bg, sch.gr, skole.hr, ISJ ... (never pattern-derived)
    is_official_mailbox: bool = False  # info-{NEISPUO}@edu.mon.bg, mail@<unit>.sch.gr, nipkerasia@sch.gr


def domain_matches_org(domain: str, org_site_key: str | None) -> bool:
    """True when the email domain is the org's site key or a subdomain of it (mail.muzej.hr).

    Shared institutional hosts never count as the org's own domain (edu.mon.bg, bare sch.gr/skole.hr,
    ISJ county domains, *.syzefxis.gov.gr); their tenant subdomains (os-a.skole.hr,
    nip-x.thess.sch.gr) match only their own full host.
    """
    if not org_site_key or "/" in org_site_key:  # sites.google.com/view/... keys have no mail domain
        return False
    host, key = to_ascii_domain(domain), to_ascii_domain(org_site_key)
    if not host or not key or not is_org_own_host(host) or not is_org_own_host(key):
        return False
    if shared_institution(host) is not None:
        return host == key
    return host == key or host.endswith("." + key)


def _looks_like_name(local: str) -> bool:
    """'ivana.horvat', 'i.horvat', 'horvat_ivana': two alphabetic tokens joined by . _ or -."""
    if not _LOCAL_SEP_RE.search(local):
        return False
    tokens = local_tokens(local)
    return (
        len(tokens) == 2
        and all(_NAME_TOKEN_RE.match(t) or len(t) == 1 for t in tokens)
        and max(map(len, tokens)) >= 3
    )


def _org_tokens(org_name: str | None) -> frozenset[str]:
    if not org_name:
        return frozenset()
    return frozenset(t for t in normalise_for_match(org_name).split() if len(t) >= 4)


def _shared_host_class(local: str, domain: str) -> EmailClass | None:
    """Class of an unlinked, role-word-free address on a shared institutional host (None = own domain)."""
    host = to_ascii_domain(domain)
    entry = shared_institution(host) if host else None
    if entry is None or is_org_own_host(domain):  # not institutional, or a tenant's own host
        return None
    if entry.unlinked == "role":
        return "role"
    if entry.unlinked == "name_like":
        return "personal_work" if _looks_like_name(local) else "role"
    return "personal_work"


def classify_email(
    email: str,
    org_site_key: str | None = None,
    person_names: Iterable[str] | None = None,
    *,
    org_name: str | None = None,
    lang: Lang | None = None,
) -> EmailClassification:
    """Classify an address for tiering.

    Free-mail: personal_freemail when it carries a known person's name (or looks like
    'ime.prezime' without org words), otherwise org_freemail (udruga.sport@gmail.com,
    chitalishte_razlog@abv.bg). Other domains: personal_work when linked to a person or free of
    role/org words, role for generic and title mailboxes (info@, ured@, ravnatelj@, muzejsplit@).
    `org_name` tokens in the local part mark it as the org's mailbox.

    Shared institutional domains (see bizhack.email.institutional) are never 'personal_work' just
    because of the domain: the official mailbox (info-2208075@edu.mon.bg, mail@<unit>.sch.gr,
    nipkerasia@sch.gr) is always 'role'; otherwise a linked person gives personal_work, and an
    unlinked address follows the domain's rule (ISJ county domains: role; edu.mon.bg and gov-shared
    hosts: personal_work only when name-shaped; bare sch.gr/skole.hr: personal_work). `lang`
    ('bg', 'el', 'ro', ...) is passed to name linking. Raises ValueError when `email` has no '@'.
    """
    local, domain = split_email(email.lower())
    freemail = is_freemail_domain(domain)
    shared = not freemail and is_shared_institutional(domain)
    official = shared and is_official_mailbox(email)
    person = link_email_to_names(email, person_names, lang=lang) if person_names and not official else None
    if person is not None and "".join(local_tokens(local)) in ROLE_LOCALPARTS:
        person = None  # a person literally named 'Info' does not turn info@ into a personal box
    role = official or is_role_localpart(local)
    org_word = role or has_org_token(local, _org_tokens(org_name))

    cls: EmailClass
    if freemail:
        if person is not None:
            cls = "personal_freemail"
        elif org_word:
            cls = "org_freemail"
        else:
            cls = "personal_freemail" if _looks_like_name(local) else "org_freemail"
    elif person is not None:
        cls = "personal_work"
    elif org_word:
        cls = "role"
    else:
        cls = (_shared_host_class(local, domain) if shared else None) or "personal_work"
    return EmailClassification(
        cls,
        freemail,
        domain_matches_org(domain, org_site_key),
        cls == "role" or role,
        person,
        shared,
        official,
    )
