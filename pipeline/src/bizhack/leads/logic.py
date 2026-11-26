"""S11 lead picking (pure): best people (T1 before T2) x best contact (by tier).

A person is eligible when their persona is one of the campaign's personas (any T1/T2 persona when
the campaign lists none). Each eligible person is paired with their own contacts and the org-level
ones; the pair's tier is recomputed with email.tiering for a named person. Up to
max_people_per_org leads per org; without an eligible person the org gets one org-level (tier D)
lead when it has any contact.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from bizhack.email.tiering import contact_tier, meets_min_tier, tier_rank

_ROLE_RANK = {"T1": 0, "T2": 1}
_CLASS_RANK = {"personal_work": 0, "role": 1, "personal_freemail": 2, "org_freemail": 3}


@dataclass(frozen=True)
class PersonRow:
    id: UUID
    full_name: str
    persona_key: str | None
    role_tier: str | None


@dataclass(frozen=True)
class ContactRow:
    id: UUID
    channel: str
    value: str
    person_id: UUID | None
    email_class: str | None
    provenance: str
    verify_status: str | None


@dataclass(frozen=True)
class LeadPick:
    person_id: UUID | None
    contact_id: UUID | None
    tier: str
    persona_key: str | None
    score: float


def pair_tier(named: bool, contact: ContactRow | None, has_phone_or_linkedin: bool) -> str:
    if contact is None:
        return contact_tier(named, None, None, None, has_phone_or_linkedin)
    if contact.channel == "email":
        cls = contact.email_class
        return contact_tier(named, cls, contact.provenance, contact.verify_status, has_phone_or_linkedin)
    return contact_tier(named, None, contact.provenance, None, True)


def _contact_key(c: ContactRow, tier: str, own: bool) -> tuple[int, int, int, int]:
    return (
        tier_rank(tier),
        0 if own else 1,
        0 if c.channel == "email" else 1,
        _CLASS_RANK.get(c.email_class or "", 4),
    )


def best_contact(person: PersonRow | None, contacts: Sequence[ContactRow]) -> tuple[ContactRow | None, str]:
    """(contact, tier) for a person (None = the org itself)."""
    pid = person.id if person else None
    usable = [c for c in contacts if c.person_id is None or c.person_id == pid]
    has_phone = any(c.channel in ("phone", "linkedin") for c in usable)
    named = person is not None
    if not usable:
        return None, pair_tier(named, None, False)
    scored = [(c, pair_tier(named, c, has_phone)) for c in usable]
    c, tier = min(
        scored, key=lambda ct: _contact_key(ct[0], ct[1], ct[0].person_id == pid and pid is not None)
    )
    return c, tier


def eligible(person: PersonRow, personas: Sequence[str]) -> bool:
    if person.role_tier not in _ROLE_RANK or not person.persona_key:
        return False
    return not personas or person.persona_key in personas


def choose_leads(
    persons: Sequence[PersonRow],
    contacts: Sequence[ContactRow],
    *,
    personas: Sequence[str] = (),
    max_people: int = 2,
    confidence: float | None = None,
) -> list[LeadPick]:
    conf = confidence or 0.0
    picks: list[LeadPick] = []
    for p in persons:
        if not eligible(p, personas):
            continue
        contact, tier = best_contact(p, contacts)
        if contact is None:
            continue
        score = (6 - tier_rank(tier)) * 10 + (2 - _ROLE_RANK[p.role_tier or "T2"]) * 2 + conf
        picks.append(LeadPick(p.id, contact.id, tier, p.persona_key, round(score, 3)))
    picks.sort(key=lambda lp: (-lp.score, str(lp.person_id)))
    picks = picks[: max(1, max_people)]
    if not picks:
        contact, tier = best_contact(None, contacts)
        if contact is not None:
            picks.append(LeadPick(None, contact.id, tier, None, round(conf, 3)))
    return picks


def counted(tier: str, min_tier: str | None) -> bool:
    """Whether a lead counts towards the campaign target (meets min_contact_tier)."""
    return True if not min_tier else meets_min_tier(tier, min_tier)


def counted_flags(picks: Sequence[LeadPick], min_tier: str | None, lead_unit: str = "org") -> list[bool]:
    """Per pick (best first): does it count toward lead_target? Each pick must meet min_contact_tier;
    with lead_unit 'org' only the org's best qualifying pick counts (one per org), with 'person' all."""
    flags: list[bool] = []
    taken = False
    for p in picks:
        ok = counted(p.tier, min_tier)
        if lead_unit == "org":
            ok = ok and not taken
            taken = taken or ok
        flags.append(ok)
    return flags
