"""Shared institutional mail domains: one state/education domain used by many organisations.

These are neither free-mail nor an organisation's own domain (research 04 + 02):

- edu.mon.bg (BG): the Ministry of Education's Microsoft 365 tenant for ~4k schools and kindergartens.
  info-{NEISPUO}@edu.mon.bg (6-7 digit institution code) is the OFFICIAL org mailbox; staff also have
  personal accounts whose format is not official, so they are used only when the school publishes them.
- sch.gr (GR): every public school has its own subdomain, mail@<unit>.<area>.sch.gr, so the full host
  is that school's org domain. Bare @sch.gr holds both school mailboxes (unit codes such as
  nipkerasia@, 1nipkarditsomkar@) and personal teacher accounts.
- skole.hr (HR, CARNET): os-x.skole.hr is the school's own host; ime.prezime@skole.hr is a personal
  AAI@EduHr account on the shared root and is never derived by pattern.
- *.syzefxis.gov.gr, kep.gov.gr, moj.gov.gr (GR 'gov-shared'): public-sector mail shared by many bodies.
- RO county school inspectorate (ISJ) domains (isjalba.ro, isj.sv.edu.ro, sN.ismb.ro, ...): every
  school in the county has role mailboxes there (sc.abrud@isjalba.ro), so an address is a role
  mailbox unless it is linked to a known person.
- The other packs' academic / government networks (lexicons/countries.yaml, normalise.web.SHARED_HOSTS):
  carnet.hr and gov.hr (HR), rs.ba (BA), arnes.si (SI), rks-gov.net (XK). <unit>.<suffix> is one body's
  own host (mzo.gov.hr, arbk.rks-gov.net). The bare root can be shared by many bodies' staff, so an
  address there is personal only when the local part looks like a name. guest.arnes.si is free-mail
  (lexicons.FREEMAIL_DOMAINS), which classify checks first.

Rules for all of them: never learn a domain pattern across them and never guess addresses there
(patterns.can_derive), never treat the shared host as the org's own domain (classify.domain_matches_org).
"""

from __future__ import annotations

from typing import Literal, NamedTuple

import regex

from bizhack.email.address import split_email, to_ascii_domain

__all__ = [
    "SHARED_INSTITUTIONAL_DOMAINS",
    "SharedInstitution",
    "Unlinked",
    "is_official_mailbox",
    "is_org_own_host",
    "is_shared_institutional",
    "neispuo_code",
    "shared_institution",
]

# Class of an address on the shared host itself when it is not linked to a known person and carries
# no role/org word: 'personal' (staff accounts are the norm), 'name_like' (personal only when the
# local part looks like a name, else a role mailbox), 'role' (institutional role mailbox).
Unlinked = Literal["personal", "name_like", "role"]


class SharedInstitution(NamedTuple):
    suffix: str  # the shared domain; subdomains belong to it too
    country: str  # ISO 3166-1 alpha-2
    tenant_subdomains: bool  # True: each <unit>.<suffix> host is one organisation's own mail domain
    unlinked: Unlinked  # see Unlinked; applies to the shared host(s), not to tenant subdomains
    official_mailbox: regex.Pattern[str] | None  # local parts on the shared host that are official org boxes
    tenant_official: regex.Pattern[str] | None  # official mailbox local part on tenant subdomains
    note: str


# Greek school unit codes used as bare @sch.gr local parts (research 04: nip/dim/gym/lyk/epal + place;
# gel/eek/sek/eepek/eeeek are domain knowledge). nip (νηπιαγωγείο), gym, epal may be glued to the place
# name (nipkerasia, 2gym-perist); dim/lyk/gel need a digit prefix or a separator because Dimitris,
# Dimakis, Lykourgos and Gelagotis start the same way.
_GR_UNIT_CODE_RE = regex.compile(
    r"^(?:\d+[._-]?)?(?:nip|gym|epal|eepek|eeeek)(?:[._-]?[a-z0-9])"
    r"|^\d+[._-]?(?:dim|lyk|gel|eek|sek)[._-]?[a-z0-9]"
    r"|^(?:dim|lyk|gel|eek|sek)[._-][a-z0-9]"
)
_NEISPUO_RE = regex.compile(r"^info-(\d{6,7})$")
_MAIL_RE = regex.compile(r"^mail$")


def _role_host(suffix: str, note: str) -> SharedInstitution:
    """RO county school-inspectorate style host: every unlinked address is a school's role mailbox."""
    return SharedInstitution(suffix, "RO", False, "role", None, None, note)


def _gov_shared(suffix: str, note: str) -> SharedInstitution:
    """GR 'gov-shared' host: clerk (person-level) mailboxes and body mailboxes of many bodies."""
    return SharedInstitution(suffix, "GR", False, "name_like", None, None, note)


def _network(suffix: str, country: str, note: str) -> SharedInstitution:
    """Academic / government network: <unit>.<suffix> is one body's host, the bare root is shared."""
    return SharedInstitution(suffix, country, True, "name_like", None, None, note)


_ENTRIES: tuple[SharedInstitution, ...] = (
    SharedInstitution(
        "edu.mon.bg", "BG", False, "name_like", _NEISPUO_RE, None,
        "MON Microsoft 365 tenant; info-{NEISPUO}@ is the official org mailbox",
    ),
    SharedInstitution(
        "sch.gr", "GR", True, "personal", _GR_UNIT_CODE_RE, _MAIL_RE,
        "Panhellenic School Network; mail@<unit>.<area>.sch.gr per school",
    ),
    SharedInstitution(
        "skole.hr", "HR", True, "personal", None, None,
        "CARNET; os-x.skole.hr per school, ime.prezime@skole.hr AAI accounts",
    ),
    _gov_shared("syzefxis.gov.gr", "public-sector network, per-body subdomains"),
    _gov_shared("kep.gov.gr", "citizen service centres"),
    _gov_shared("moj.gov.gr", "justice ministry and courts"),
    # Academic / government networks of the other packs (normalise.web.SHARED_HOSTS).
    _network("carnet.hr", "HR", "CARNET academic network; <institution>.carnet.hr hosts"),
    _network("gov.hr", "HR", "government; <body>.gov.hr per ministry or agency"),
    _network("rs.ba", "BA", "Republika Srpska institutions; <body>.rs.ba"),
    _network("arnes.si", "SI", "ARNES academic network; guest.arnes.si is free-mail"),
    _network("rks-gov.net", "XK", "Kosovo government; <body>.rks-gov.net per ministry or agency"),
    # Romanian county school inspectorates (ISJ) and the Bucharest ISMB sector hosts (s3.ismb.ro).
    _role_host("isjalba.ro", "ISJ Alba"),
    _role_host("isjolt.ro", "ISJ Olt"),
    _role_host("isjbuzau.ro", "ISJ Buzău"),
    _role_host("isjneamt.ro", "ISJ Neamț"),
    _role_host("eduhr.ro", "ISJ Harghita"),
    _role_host("scolidb.ro", "ISJ Dâmbovița"),
    _role_host("ismb.ro", "ISMB Bucharest, sector hosts sN.ismb.ro"),
    _role_host("isj.sv.edu.ro", "ISJ Suceava"),
    # Ministry of Education domain; other counties' isj.<xx>.edu.ro hosts fall under it.
    _role_host("edu.ro", "Ministry of Education and isj.<xx>.edu.ro county hosts"),
)  # fmt: skip

SHARED_INSTITUTIONAL_DOMAINS: dict[str, SharedInstitution] = {e.suffix: e for e in _ENTRIES}


def shared_institution(domain: str) -> SharedInstitution | None:
    """The most specific shared institutional entry for a domain or any of its parents, else None.

    'nip-x.thess.sch.gr' -> sch.gr, 'isj.sv.edu.ro' -> isj.sv.edu.ro (not edu.ro), 'muzej.hr' -> None.
    """
    host = to_ascii_domain(domain)
    if host is None:
        return None
    labels = host.split(".")
    for i in range(len(labels) - 1):
        if entry := SHARED_INSTITUTIONAL_DOMAINS.get(".".join(labels[i:])):
            return entry
    return None


def is_shared_institutional(domain: str) -> bool:
    """True for a shared state/education mail domain or a host under it (edu.mon.bg, sch.gr and
    nip-x.thess.sch.gr, skole.hr and os-x.skole.hr, *.syzefxis.gov.gr, RO ISJ domains, gov.hr,
    rks-gov.net, ...). Patterns are never learned or guessed there."""
    return shared_institution(domain) is not None


def _is_tenant(host: str, entry: SharedInstitution) -> bool:
    return entry.tenant_subdomains and host != entry.suffix


def is_org_own_host(domain: str) -> bool:
    """False for a shared host that cannot identify one organisation (edu.mon.bg, bare sch.gr or
    skole.hr, ISJ and gov-shared hosts); True for tenant subdomains (nip-x.thess.sch.gr, os-x.skole.hr)
    and for every non-institutional domain. Free-mail is not considered here."""
    host = to_ascii_domain(domain)
    if host is None:
        return False
    entry = shared_institution(host)
    return entry is None or _is_tenant(host, entry)


def is_official_mailbox(email: str) -> bool:
    """True for a shared domain's official organisation mailbox: info-{NEISPUO}@edu.mon.bg,
    mail@<unit>.<area>.sch.gr and school unit-code mailboxes on bare sch.gr (nipkerasia@sch.gr)."""
    try:
        local, domain = split_email(email.strip().lower())
    except ValueError:
        return False
    host = to_ascii_domain(domain)
    entry = shared_institution(host) if host else None
    if entry is None or host is None:
        return False
    pattern = entry.tenant_official if _is_tenant(host, entry) else entry.official_mailbox
    return bool(pattern and pattern.search(local))


def neispuo_code(email: str) -> str | None:
    """The Bulgarian NEISPUO institution code of an official info-{code}@edu.mon.bg mailbox, else None.

    'info-2208075@edu.mon.bg' -> '2208075' (75 ОУ Sofia); the org_identifier value for scheme BG_NEISPUO.
    """
    try:
        local, domain = split_email(email.strip().lower())
    except ValueError:
        return None
    if to_ascii_domain(domain) != "edu.mon.bg":
        return None
    m = _NEISPUO_RE.match(local)
    return m.group(1) if m else None
