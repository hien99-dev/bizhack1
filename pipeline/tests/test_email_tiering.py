"""Contact tier matrix (A1/A2/B1/B2/C/D) and helpers."""

from __future__ import annotations

import pytest

from bizhack.email.tiering import TIERS, best_tier, contact_tier, meets_min_tier, tier_rank

# (named DM, email_class, provenance, verify_status, phone/LinkedIn) -> tier
MATRIX = [
    # A1: org-published personal work email, valid; catch-all accepted because the org published it
    (True, "personal_work", "org_published", "valid", False, "A1"),
    (True, "personal_work", "registry", "valid", False, "A1"),
    (True, "personal_work", "org_social", "valid", True, "A1"),
    (True, "personal_work", "org_published", "catch_all", False, "A1"),
    # A2: derived and verified, never on catch-all
    (True, "personal_work", "pattern", "valid", False, "A2"),
    (True, "personal_work", "finder", "valid", False, "A2"),
    (True, "personal_work", "finder:icypeas", "valid", False, "A2"),
    (True, "personal_work", "vendor:companywall", "valid", False, "A2"),
    (True, "personal_work", "pattern", "catch_all", True, "C"),
    (True, "personal_work", "pattern", "catch_all", False, "D"),
    # unverified / dead work addresses do not qualify
    (True, "personal_work", "org_published", "unknown", True, "C"),
    (True, "personal_work", "org_published", "not_checked", True, "C"),
    (True, "personal_work", "org_published", None, False, "D"),
    (True, "personal_work", "org_published", "invalid", True, "C"),
    (True, "personal_work", "pattern", "disposable", False, "D"),
    (True, "personal_work", None, "valid", True, "C"),
    # B1: verified org-domain role mailbox
    (True, "role", "org_published", "valid", False, "B1"),
    (True, "role", "registry", "valid", False, "B1"),
    (True, "role", "pattern", "valid", False, "B1"),
    (True, "role", "org_published", "catch_all", False, "B1"),
    (True, "role", "pattern", "catch_all", True, "C"),
    (True, "role", "org_published", "invalid", True, "C"),
    (True, "role", "org_published", "unknown", False, "D"),
    # B2: org-published free-mail (not SMTP-verified)
    (True, "org_freemail", "registry", "freemail_published", False, "B2"),
    (True, "org_freemail", "org_published", None, True, "B2"),
    (True, "org_freemail", "org_social", "unknown", False, "B2"),
    (True, "personal_freemail", "org_published", "freemail_published", False, "B2"),
    (True, "org_freemail", "pattern", "valid", True, "C"),  # derived free-mail never counts
    (True, "org_freemail", "registry", "invalid", True, "C"),
    # C / D: no qualifying email
    (True, None, None, None, True, "C"),
    (True, None, None, None, False, "D"),
    # D: no named decision-maker, whatever the email
    (False, "personal_work", "org_published", "valid", True, "D"),
    (False, "role", "org_published", "valid", True, "D"),
    (False, "org_freemail", "registry", "freemail_published", False, "D"),
    (False, None, None, None, True, "D"),
]


@pytest.mark.parametrize(("named", "cls", "prov", "status", "phone", "expected"), MATRIX)
def test_contact_tier_matrix(named, cls, prov, status, phone, expected):
    assert contact_tier(named, cls, prov, status, phone) == expected


def test_best_tier():
    assert best_tier(["C", "B1", "D", "A2"]) == "A2"
    assert best_tier(["D", None, "B2"]) == "B2"
    assert best_tier([]) is None
    assert best_tier([None]) is None


def test_rank_helpers():
    assert [tier_rank(t) for t in TIERS] == [0, 1, 2, 3, 4, 5]
    assert meets_min_tier("A1", "B1") and meets_min_tier("B1", "B1")
    assert not meets_min_tier("B2", "B1")
