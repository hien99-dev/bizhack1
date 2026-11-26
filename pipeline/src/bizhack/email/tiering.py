"""Contact tiers A1-D (PLAN.md "Contact tiers"; reported per tier, never blended).

A1  named DM + org-published own work email, valid (catch-all counts: publication stands in)
A2  named DM + pattern/finder/vendor-derived work email, valid and not catch-all
B1  named DM + verified org-domain role mailbox (catch-all ok only when org-published)
B2  named DM + org-published free-mail (org_freemail or personal_freemail; policy may hold the latter)
C   named DM + phone / LinkedIn / form only (also: an email exists but does not qualify)
D   org-level only
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from bizhack.email.classify import EmailClass

Tier = Literal["A1", "A2", "B1", "B2", "C", "D"]
Provenance = Literal["org_published", "registry", "org_social", "pattern", "finder", "vendor"]

TIERS: tuple[Tier, ...] = ("A1", "A2", "B1", "B2", "C", "D")
PUBLISHED: frozenset[str] = frozenset({"org_published", "registry", "org_social"})
DERIVED: frozenset[str] = frozenset({"pattern", "finder", "vendor"})
_DEAD = frozenset({"invalid", "disposable"})


def _base_provenance(provenance: str | None) -> str | None:
    """'finder:icypeas' / 'vendor:companywall' -> 'finder' / 'vendor'."""
    return provenance.split(":", 1)[0] if provenance else None


def _email_tier(email_class: EmailClass, provenance: str | None, status: str | None) -> Tier | None:
    published = provenance in PUBLISHED
    if status in _DEAD:
        return None
    if email_class == "personal_work":
        if published and status in ("valid", "catch_all"):
            return "A1"
        if provenance in DERIVED and status == "valid":
            return "A2"
    elif email_class == "role":
        if status == "valid" or (published and status == "catch_all"):
            return "B1"
    elif published:  # org_freemail / personal_freemail: never SMTP-verified, publication is the proof
        return "B2"
    return None


def contact_tier(
    has_named_person: bool,
    email_class: EmailClass | None,
    provenance: str | None,
    verify_status: str | None,
    has_phone_or_linkedin: bool,
) -> Tier:
    """Tier for one person/org contact.

    provenance: org_published | registry | org_social | pattern | finder[:<v>] | vendor[:<v>].
    verify_status: valid | invalid | catch_all | unknown | disposable | freemail_published |
    not_checked | None. Unverified work/role addresses ('unknown', 'not_checked', None) do not
    reach A/B1 and fall back to C (or D without a phone/LinkedIn channel).
    """
    if not has_named_person:
        return "D"
    if email_class is not None:
        tier = _email_tier(email_class, _base_provenance(provenance), verify_status)
        if tier is not None:
            return tier
    return "C" if has_phone_or_linkedin else "D"


def tier_rank(tier: Tier) -> int:
    """0 for A1 (best) ... 5 for D."""
    return TIERS.index(tier)


def best_tier(tiers: Iterable[Tier | None]) -> Tier | None:
    """Best tier among contacts (A1 > A2 > B1 > B2 > C > D); None when there are none."""
    present = [t for t in tiers if t is not None]
    return min(present, key=tier_rank) if present else None


def meets_min_tier(tier: Tier, min_tier: Tier) -> bool:
    """True when `tier` is at least as good as the campaign's min_contact_tier."""
    return tier_rank(tier) <= tier_rank(min_tier)
