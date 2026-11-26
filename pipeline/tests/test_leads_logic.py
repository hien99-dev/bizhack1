"""S11 lead picking and CSV rendering (pure)."""

from __future__ import annotations

import csv
import io
from uuid import uuid4

from bizhack.leads import (
    EXPORT_COLUMNS,
    ContactRow,
    PersonRow,
    best_contact,
    choose_leads,
    counted,
    rows_to_csv,
)

OWNER = PersonRow(uuid4(), "Milica Jovanović", "owner", "T1")
MANAGER = PersonRow(uuid4(), "Ana Petrović", "playroom_manager", "T2")
ANIMATOR = PersonRow(uuid4(), "Stefan Ilić", None, None)
STAFF = PersonRow(uuid4(), "Jovan Jović", "staff", "T3")


def contact(channel, value, person=None, cls=None, prov="org_published", status="unknown"):
    return ContactRow(uuid4(), channel, value, person.id if person else None, cls, prov, status)


OWNER_MAIL = contact("email", "milica@zeka.rs", OWNER, "personal_work")
INFO = contact("email", "info@zeka.rs", None, "role")
GMAIL = contact("email", "zeka@gmail.com", None, "org_freemail", status="freemail_published")
PHONE = contact("phone", "+381214567890", None, prov="vendor:maps", status="not_checked")


def test_owner_gets_the_best_tier_contact() -> None:
    c, tier = best_contact(OWNER, [OWNER_MAIL, INFO, GMAIL, PHONE])
    assert (c, tier) == (GMAIL, "B2")  # published free-mail beats unverified work mail (C)
    c, tier = best_contact(OWNER, [OWNER_MAIL, INFO, PHONE])
    assert (c, tier) == (OWNER_MAIL, "C")  # tie on C: own address first, email before phone
    verified = contact("email", "milica@zeka.rs", OWNER, "personal_work", status="valid")
    assert best_contact(OWNER, [verified, GMAIL]) == (verified, "A1")


def test_someone_elses_personal_email_is_never_used() -> None:
    c, tier = best_contact(MANAGER, [OWNER_MAIL, PHONE])
    assert (c, tier) == (PHONE, "C")


def test_choose_leads_t1_first_capped_and_persona_filtered() -> None:
    contacts = [OWNER_MAIL, INFO, PHONE]
    picks = choose_leads([MANAGER, ANIMATOR, STAFF, OWNER], contacts, max_people=2, confidence=0.9)
    assert [p.person_id for p in picks] == [OWNER.id, MANAGER.id]  # no animator, no T3
    assert picks[0].score > picks[1].score
    only_owner = choose_leads([MANAGER, OWNER], contacts, max_people=1)
    assert [p.person_id for p in only_owner] == [OWNER.id]
    marketing_only = choose_leads([MANAGER, OWNER], contacts, personas=["marketing_pr"])
    assert [(p.person_id, p.tier) for p in marketing_only] == [(None, "D")]  # org-level fallback


def test_org_without_contacts_gets_no_lead() -> None:
    assert choose_leads([OWNER], []) == []
    assert choose_leads([], []) == []


def test_counted_against_min_tier() -> None:
    assert counted("C", None)
    assert counted("B2", "B2") and not counted("C", "B2")


def test_rows_to_csv_has_agreed_columns_first() -> None:
    text = rows_to_csv(
        [
            {
                "org": "Играоница Зека",
                "org_latn": "Igraonica Zeka",
                "tier": "C",
                "confidence": 0.9411,
                "phone": None,
            }
        ]
    )
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][:18] == [
        "org", "org_latn", "city", "website", "instagram", "person", "role", "persona", "email",
        "email_class", "tier", "phone", "verdict", "confidence", "top_quote_orig", "quote_en",
        "evidence_url", "campaign",
    ]  # fmt: skip
    assert rows[0] == list(EXPORT_COLUMNS)
    data = dict(zip(rows[0], rows[1], strict=True))
    assert data["org"] == "Играоница Зека" and data["confidence"] == "0.94" and data["phone"] == ""
