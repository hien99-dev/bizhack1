"""S10 contacts: org-published emails and phones, classified, MX-checked, linked to people, tiered."""

from __future__ import annotations

from .logic import ContactDecision, Observation, PersonRef, decide, email_allowed, merge, verify_status_for
from .repo import apply_contacts, domain_facts, load_observations, load_persons
from .stage import mx_for_domains, process_contacts, verify_emails

__all__ = [
    "ContactDecision",
    "Observation",
    "PersonRef",
    "apply_contacts",
    "decide",
    "domain_facts",
    "email_allowed",
    "load_observations",
    "load_persons",
    "merge",
    "mx_for_domains",
    "process_contacts",
    "verify_emails",
    "verify_status_for",
]
