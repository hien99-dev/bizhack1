"""S10 contacts, pure parts: merge observations, classify, link to people, tier.

Inputs are every email/phone the org published (S1 discovery rows, crawled pages, S9 person emails,
S8 social business emails), as already-stored contact_point rows or page_signal arrays. Emails on
a foreign domain (web agency footers, partner orgs) are dropped unless S9 printed them next to a
person; free-mail is kept and flagged. Without a paid verifier, verify_status is
'freemail_published' (free-mail), 'invalid' (domain without MX), 'unknown' (MX ok, mailbox not
checked) or 'not_checked' (DNS failed), and email.tiering decides the tier from that.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from bizhack.email import classify_email, contact_tier, domain_matches_org, is_freemail_domain, split_email
from bizhack.email.extract import normalise_email
from bizhack.email.institutional import is_shared_institutional
from bizhack.normalise import to_e164
from bizhack.normalise.text import Lang

MAX_EMAILS = 8
MAX_PHONES = 3
_PROVENANCE_RANK = {"org_published": 0, "registry": 1, "org_social": 2}


@dataclass(frozen=True)
class Observation:
    channel: str  # email | phone
    value: str
    provenance: str = "org_published"
    source_url: str | None = None
    person_id: UUID | None = None
    excerpt: str | None = None


@dataclass(frozen=True)
class PersonRef:
    id: UUID
    full_name: str
    role_tier: str | None = None
    persona_key: str | None = None


@dataclass(frozen=True)
class ContactDecision:
    channel: str
    value: str
    value_norm: str
    provenance: str
    source_url: str | None
    person_id: UUID | None
    email_class: str | None
    verify_status: str
    tier: str
    excerpt: str | None = None
    is_freemail: bool = False


def _prov_rank(p: str) -> int:
    return _PROVENANCE_RANK.get(p, 3)


def norm_value(channel: str, value: str, region: str | None) -> str | None:
    if channel == "email":
        return normalise_email(value)
    if channel == "phone":
        return to_e164(value, region) or (value if value.startswith("+") and value[1:].isdigit() else None)
    return value.strip().lower() or None


def merge(observations: Sequence[Observation], region: str | None) -> list[Observation]:
    """One observation per (channel, value): person-linked first, then the best provenance."""
    best: dict[tuple[str, str], Observation] = {}
    order: list[tuple[str, str]] = []
    for ob in observations:
        v = norm_value(ob.channel, ob.value, region)
        if v is None:
            continue
        key = (ob.channel, v)
        ob = Observation(ob.channel, v, ob.provenance, ob.source_url, ob.person_id, ob.excerpt)
        prev = best.get(key)
        if prev is None:
            best[key] = ob
            order.append(key)
            continue
        better = (ob.person_id is not None, -_prov_rank(ob.provenance)) > (
            prev.person_id is not None,
            -_prov_rank(prev.provenance),
        )
        if better:
            best[key] = Observation(
                ob.channel,
                v,
                ob.provenance,
                ob.source_url or prev.source_url,
                ob.person_id,
                ob.excerpt or prev.excerpt,
            )
    return [best[k] for k in order]


def email_allowed(email: str, org_site_key: str | None, linked: bool) -> bool:
    """Keep org-domain, free-mail and shared-institutional addresses; foreign domains only when linked."""
    try:
        _, domain = split_email(email)
    except ValueError:
        return False
    if linked or not org_site_key:
        return True
    return (
        is_freemail_domain(domain)
        or is_shared_institutional(domain)
        or domain_matches_org(domain, org_site_key)
    )


def verify_status_for(email: str, mx: Mapping[str, bool | None], verified: Mapping[str, str]) -> str:
    _, domain = split_email(email)
    if email in verified:
        return verified[email]
    if is_freemail_domain(domain):
        return "freemail_published"
    has = mx.get(domain)
    if has is None:
        return "not_checked"
    return "unknown" if has else "invalid"


def decide(
    observations: Sequence[Observation],
    persons: Sequence[PersonRef],
    *,
    org_site_key: str | None,
    org_name: str | None,
    region: str | None,
    lang: Lang | None = None,
    mx: Mapping[str, bool | None] | None = None,
    verified: Mapping[str, str] | None = None,
) -> list[ContactDecision]:
    """Contact rows for one org. Tiers assume the org's best named decision-maker (T1/T2) for
    org-level contacts; S11 recomputes the tier per lead."""
    mx = mx or {}
    verified = verified or {}
    merged = merge(observations, region)
    names = {p.full_name: p for p in persons}
    named_dm = any(p.role_tier in ("T1", "T2") for p in persons)
    phones = [o for o in merged if o.channel == "phone"]
    has_phone = bool(phones)
    out: list[ContactDecision] = []

    emails = 0
    for ob in merged:
        if ob.channel != "email" or emails >= MAX_EMAILS:
            continue
        if not email_allowed(ob.value, org_site_key, ob.person_id is not None):
            continue
        cls = classify_email(ob.value, org_site_key, list(names), org_name=org_name, lang=lang)
        person_id = ob.person_id
        if person_id is None and cls.person and cls.person in names:
            person_id = names[cls.person].id
        status = verify_status_for(ob.value, mx, verified)
        named = person_id is not None or named_dm
        tier = contact_tier(named, cls.email_class, ob.provenance, status, has_phone)
        out.append(
            ContactDecision(
                channel="email",
                value=ob.value,
                value_norm=ob.value.lower(),
                provenance=ob.provenance,
                source_url=ob.source_url,
                person_id=person_id,
                email_class=cls.email_class,
                verify_status=status,
                tier=tier,
                excerpt=ob.excerpt,
                is_freemail=cls.is_freemail,
            )  # fmt: skip
        )
        emails += 1

    for ob in phones[:MAX_PHONES]:
        named = ob.person_id is not None or named_dm
        out.append(
            ContactDecision(
                channel="phone",
                value=ob.value,
                value_norm=ob.value,
                provenance=ob.provenance,
                source_url=ob.source_url,
                person_id=ob.person_id,
                email_class=None,
                verify_status="not_checked",
                tier=contact_tier(named, None, ob.provenance, None, True),
                excerpt=ob.excerpt,
            )  # fmt: skip
        )
    return out
