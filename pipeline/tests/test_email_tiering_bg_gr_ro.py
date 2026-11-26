"""Tiering for BG/GR/RO contacts: semantics unchanged, classification feeds the right tier.

Shared institutional official mailboxes (info-{NEISPUO}@edu.mon.bg, mail@<unit>.sch.gr, ISJ role
boxes) are B1 when verified; org addresses published on free-mail (abv.bg, yahoo.com) are B2.
"""

from __future__ import annotations

import pytest

from bizhack.email import (
    FreemailPolicy,
    VerifyResult,
    candidates,
    classify_email,
    contact_tier,
)


def _tier(email, provenance, status, *, people=None, site_key=None, phone=False, named=True):
    cls = classify_email(email, site_key, people)
    return contact_tier(named, cls.email_class, provenance, status, phone)


@pytest.mark.parametrize(
    ("email", "provenance", "status", "expected"),
    [
        # B1: named DM + verified official org mailbox on a shared institutional domain
        ("info-2208075@edu.mon.bg", "registry", "valid", "B1"),
        ("info-2208075@edu.mon.bg", "org_published", "valid", "B1"),
        ("info-2208075@edu.mon.bg", "org_published", "catch_all", "B1"),  # published: catch-all ok
        ("mail@nip-mantoul.thess.sch.gr", "registry", "valid", "B1"),
        ("nipkerasia@sch.gr", "registry", "valid", "B1"),
        ("sc.abrud@isjalba.ro", "registry", "valid", "B1"),
        ("hcc.abrud@isjalba.ro", "org_published", "catch_all", "B1"),
        ("ured@os-test.skole.hr", "org_published", "valid", "B1"),
        # unverified / dead shared mailboxes do not reach B1
        ("info-2208075@edu.mon.bg", "registry", "unknown", "D"),
        ("info-2208075@edu.mon.bg", "registry", "not_checked", "D"),
        ("info-2208075@edu.mon.bg", "registry", "invalid", "D"),
        ("info-2208075@edu.mon.bg", "pattern", "catch_all", "D"),  # derived: catch-all never counts
        # B2: named DM + org-published free-mail (never SMTP-checked)
        ("chitalishte_razlog@abv.bg", "registry", "freemail_published", "B2"),
        ("chitalishte_razlog@abv.bg", "org_published", None, "B2"),
        ("nadejda_1962.citalicte@abv.bg", "registry", "freemail_published", "B2"),
        ("scoala_gimnaziala_nr1@yahoo.com", "registry", "freemail_published", "B2"),
        ("biblioteca.comunala@yahoo.com", "org_social", "unknown", "B2"),
        ("kdap.xamogelo@gmail.com", "org_published", "freemail_published", "B2"),
        ("dkranid@otenet.gr", "registry", "freemail_published", "B2"),
        ("ivan.petrov@abv.bg", "org_published", "freemail_published", "B2"),  # personal_freemail
        ("chitalishte_razlog@abv.bg", "pattern", "valid", "D"),  # derived free-mail never counts
        # A1 only for org-published personal work addresses
        ("ivan.petrov@edu.mon.bg", "org_published", "valid", "A1"),  # the school published it
        ("ivana.horvat@skole.hr", "org_published", "valid", "A1"),
        ("b.stoychev@muzei-plovdiv.bg", "org_published", "valid", "A1"),
    ],
)
def test_bg_gr_ro_tiers(email, provenance, status, expected):
    assert _tier(email, provenance, status) == expected


def test_named_dm_with_phone_falls_back_to_c():
    assert _tier("info-2208075@edu.mon.bg", "registry", "unknown", phone=True) == "C"
    assert _tier("chitalishte_razlog@abv.bg", "pattern", "valid", phone=True) == "C"


def test_no_named_dm_is_d_whatever_the_mailbox():
    assert _tier("info-2208075@edu.mon.bg", "registry", "valid", named=False) == "D"
    assert _tier("chitalishte_razlog@abv.bg", "registry", "freemail_published", named=False) == "D"


def test_derived_addresses_cannot_exist_on_shared_domains_so_a2_is_unreachable():
    # A2 needs a derived personal_work address; shared institutional domains never get candidates.
    assert candidates("Иван", "Петров", "edu.mon.bg", lang="bg") == []
    assert candidates("Ion", "Popescu", "isjalba.ro") == []
    assert candidates("Μαρία", "Παπαδοπούλου", "nip-x.thess.sch.gr") == []


class _Inner:
    name = "inner"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def verify(self, email: str) -> VerifyResult:
        self.calls.append(email)
        return VerifyResult(email=email, status="valid", verifier=self.name)


async def test_freemail_policy_skips_bg_gr_ro_freemail_but_verifies_shared_domains():
    inner = _Inner()
    policy = FreemailPolicy(inner)
    for email in ("chitalishte_razlog@abv.bg", "scoala1@yahoo.ro", "dkranid@otenet.gr", "x@ath.forthnet.gr"):
        assert (await policy.verify(email)).status == "freemail_published"
    for email in ("info-2208075@edu.mon.bg", "mail@nip-x.thess.sch.gr", "sc.abrud@isjalba.ro"):
        assert (await policy.verify(email)).status == "valid"
    assert inner.calls == ["info-2208075@edu.mon.bg", "mail@nip-x.thess.sch.gr", "sc.abrud@isjalba.ro"]
