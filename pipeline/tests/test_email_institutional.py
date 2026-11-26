"""Shared institutional mail domains (edu.mon.bg, sch.gr, skole.hr, gov-shared GR, RO ISJ hosts, and the
academic / government networks gov.hr, carnet.hr, rs.ba, arnes.si, rks-gov.net)."""

from __future__ import annotations

import pytest

from bizhack.email import (
    SHARED_INSTITUTIONAL_DOMAINS,
    can_derive,
    candidates,
    classify_email,
    domain_matches_org,
    infer_pattern,
    is_freemail_domain,
    is_official_mailbox,
    is_org_own_host,
    is_shared_institutional,
    neispuo_code,
    shared_institution,
)
from bizhack.email.patterns import NO_DERIVE_SUFFIXES
from bizhack.normalise import site_key


@pytest.mark.parametrize(
    ("domain", "expected"),
    [
        ("edu.mon.bg", True),
        ("EDU.MON.BG", True),
        ("mon.bg", False),  # the ministry's own domain is not the shared school tenant
        ("sch.gr", True),
        ("nip-mantoul.thess.sch.gr", True),
        ("2gym-perist.att.sch.gr", True),
        ("skole.hr", True),
        ("os-test.skole.hr", True),
        ("thessaloniki.syzefxis.gov.gr", True),
        ("kep.gov.gr", True),
        ("moj.gov.gr", True),
        ("gov.gr", False),
        ("isjalba.ro", True),
        ("isjolt.ro", True),
        ("isjbuzau.ro", True),
        ("isjneamt.ro", True),
        ("eduhr.ro", True),
        ("scolidb.ro", True),
        ("s3.ismb.ro", True),
        ("isj.sv.edu.ro", True),
        ("isj.cj.edu.ro", True),  # any county's isj.<xx>.edu.ro host sits under edu.ro
        ("muzej.hr", False),
        ("abv.bg", False),
        ("otenet.gr", False),  # an ISP free-mail domain, not institutional
        ("not a domain", False),
    ],
)
def test_is_shared_institutional(domain, expected):
    assert is_shared_institutional(domain) is expected


def test_registry_shape_and_most_specific_entry():
    assert {"edu.mon.bg", "sch.gr", "skole.hr", "isjalba.ro", "syzefxis.gov.gr"} <= set(
        SHARED_INSTITUTIONAL_DOMAINS
    )
    assert shared_institution("isj.sv.edu.ro").suffix == "isj.sv.edu.ro"  # not the edu.ro parent
    assert shared_institution("isj.cj.edu.ro").suffix == "edu.ro"
    assert shared_institution("nip-x.thess.sch.gr").country == "GR"
    assert shared_institution("edu.mon.bg").country == "BG"
    assert shared_institution("muzej.hr") is None
    # Every entry belongs to a country pack (lexicons/countries.yaml lists it under that country).
    packs = {"RS", "HR", "BA", "ME", "MK", "SI", "AL", "XK", "BG", "GR", "RO"}
    assert all(e.country in packs for e in SHARED_INSTITUTIONAL_DOMAINS.values())


@pytest.mark.parametrize(
    ("email", "site", "expected_class", "own"),
    [
        # <body>.<network> is one body's own host; the bare network root is shared.
        ("ured@mzo.gov.hr", "https://mzo.gov.hr/", "role", True),
        ("info@arbk.rks-gov.net", "https://arbk.rks-gov.net/", "role", True),
        ("arta.krasniqi@rks-gov.net", "https://arbk.rks-gov.net/", "personal_work", False),
        ("xyz12@rks-gov.net", None, "role", False),
        ("ana.horvat@carnet.hr", None, "personal_work", False),
        ("tajnistvo@os-x.splet.arnes.si", "https://os-x.splet.arnes.si/", "role", True),
        ("info@mp.rs.ba", "https://mp.rs.ba/", "role", True),
    ],
)
def test_academic_and_government_networks(email, site, expected_class, own):
    cls = classify_email(email, org_site_key=site_key(site) if site else None)
    assert (cls.email_class, cls.domain_matches_org, cls.is_shared_institutional) == (
        expected_class,
        own,
        True,
    )
    assert not can_derive(email.split("@")[1])


def test_free_mail_inside_a_shared_network_is_free_mail():
    cls = classify_email("os.x@guest.arnes.si")  # ARNES guest accounts: free-mail beats shared arnes.si
    assert cls.is_freemail and not cls.is_shared_institutional


def test_institutional_domains_are_never_freemail():
    for domain in ("edu.mon.bg", "sch.gr", "nip-x.thess.sch.gr", "skole.hr", "isjalba.ro", "kep.gov.gr"):
        assert not is_freemail_domain(domain)
        assert classify_email(f"x@{domain}").is_freemail is False


@pytest.mark.parametrize(
    ("domain", "expected"),
    [
        ("nip-mantoul.thess.sch.gr", True),  # a school's own subdomain
        ("os-a.skole.hr", True),
        ("sch.gr", False),  # bare shared root
        ("skole.hr", False),
        ("edu.mon.bg", False),  # one tenant for ~4k institutions
        ("isjalba.ro", False),
        ("s3.ismb.ro", False),  # sector hosts are shared, not tenants
        ("a.syzefxis.gov.gr", False),
        ("muzej.hr", True),
        ("not a domain", False),
    ],
)
def test_is_org_own_host(domain, expected):
    assert is_org_own_host(domain) is expected


@pytest.mark.parametrize(
    ("email", "expected"),
    [
        ("info-2208075@edu.mon.bg", True),  # 75 ОУ Sofia, research example
        ("INFO-2208075@EDU.MON.BG", True),
        ("info-123456@edu.mon.bg", True),
        ("info-22@edu.mon.bg", False),  # NEISPUO codes have 6-7 digits
        ("info@edu.mon.bg", False),
        ("ivan.petrov@edu.mon.bg", False),
        ("info-2208075@mon.bg", False),
        ("mail@nip-mantoul.thess.sch.gr", True),
        ("mail@2gym-perist.att.sch.gr", True),
        ("info@nip-mantoul.thess.sch.gr", False),
        ("nipkerasia@sch.gr", True),  # bare sch.gr unit-code mailboxes (registry examples)
        ("1nipkarditsomkar@sch.gr", True),
        ("nippala@sch.gr", True),
        ("2gym-perist@sch.gr", True),
        ("epal-xanthis@sch.gr", True),
        ("1dim-volou@sch.gr", True),
        ("dim-volou@sch.gr", True),
        ("dimakis@sch.gr", False),  # 'dim' glued to letters is a surname, not a unit code
        ("dimitra.k@sch.gr", False),
        ("lykourgos@sch.gr", False),
        ("gpapadop@sch.gr", False),
        ("mail@sch.gr", False),
        ("ured@os-a.skole.hr", False),
        ("info@muzej.hr", False),
        ("not-an-email", False),
    ],
)
def test_is_official_mailbox(email, expected):
    assert is_official_mailbox(email) is expected


def test_neispuo_code():
    assert neispuo_code("info-2208075@edu.mon.bg") == "2208075"
    assert neispuo_code(" Info-1234567@Edu.Mon.Bg ") == "1234567"
    assert neispuo_code("info-2208075@abv.bg") is None
    assert neispuo_code("ivan@edu.mon.bg") is None
    assert neispuo_code("nope") is None


@pytest.mark.parametrize(
    ("email", "people", "expected"),
    [
        # BG: the official MON mailbox is the org's role box; staff accounts only when name-shaped/linked
        ("info-2208075@edu.mon.bg", None, "role"),
        ("info-2208075@edu.mon.bg", ["Иван Петров"], "role"),
        ("ivan.petrov@edu.mon.bg", None, "personal_work"),
        ("ipetrov@edu.mon.bg", ["Иван Петров"], "personal_work"),
        ("ou75sofia@edu.mon.bg", None, "role"),  # unknown token on the shared tenant: not personal
        ("2208075@edu.mon.bg", None, "role"),
        ("direktor@edu.mon.bg", None, "role"),
        # GR: mail@<unit>.sch.gr and bare unit codes are school mailboxes; other bare sch.gr = teacher
        ("mail@nip-mantoul.thess.sch.gr", None, "role"),
        ("nipkerasia@sch.gr", None, "role"),
        ("1nipkarditsomkar@sch.gr", ["Νίκος Παπάς"], "role"),
        ("gpapadop@sch.gr", None, "personal_work"),
        ("g.papadopoulos@sch.gr", ["Γεώργιος Παπαδόπουλος"], "personal_work"),
        ("g.papadopoulos@thessaloniki.syzefxis.gov.gr", None, "personal_work"),  # clerk mailbox
        ("dimos@kep.gov.gr", None, "role"),
        # HR: CARNET AAI accounts on the bare root are personal, school subdomains are the school's
        ("ivana.horvat@skole.hr", None, "personal_work"),
        ("ured@os-test.skole.hr", None, "role"),
        ("ivana.horvat@os-test.skole.hr", ["Ivana Horvat"], "personal_work"),
        # RO: ISJ county domains hold the schools' role mailboxes unless linked to a known person
        ("hcc.abrud@isjalba.ro", None, "role"),
        ("sc.abrud@isjalba.ro", None, "role"),
        ("ion.popescu@isjalba.ro", None, "role"),  # name-shaped but not linked: still a role box
        ("ion.popescu@isjalba.ro", ["Ion Popescu"], "personal_work"),
        ("gradinita3@s3.ismb.ro", None, "role"),
        ("liceul.eminescu@isj.sv.edu.ro", None, "role"),
    ],
)
def test_classify_on_shared_institutional_domains(email, people, expected):
    c = classify_email(email, None, people)
    assert c.email_class == expected
    assert c.is_shared_institutional is True
    assert c.is_freemail is False


def test_classification_flags_for_official_mailbox():
    c = classify_email("info-2208075@edu.mon.bg", "edu.mon.bg")
    assert c.email_class == "role" and c.is_role and c.is_official_mailbox and c.is_shared_institutional
    assert c.domain_matches_org is False  # edu.mon.bg is never the school's own domain
    plain = classify_email("info@muzej.hr", "muzej.hr")
    assert (plain.is_shared_institutional, plain.is_official_mailbox) == (False, False)


@pytest.mark.parametrize(
    ("domain", "key", "expected"),
    [
        ("nip-mantoul.thess.sch.gr", "nip-mantoul.thess.sch.gr", True),  # full host is the org domain
        ("nip-mantoul.thess.sch.gr", "thess.sch.gr", False),  # the area is not the school
        ("nip-mantoul.thess.sch.gr", "sch.gr", False),
        ("sch.gr", "sch.gr", False),
        ("edu.mon.bg", "edu.mon.bg", False),
        ("isjalba.ro", "isjalba.ro", False),
        ("s3.ismb.ro", "ismb.ro", False),
        ("os-a.skole.hr", "skole.hr", False),
        ("os-a.skole.hr", "os-a.skole.hr", True),
        ("mail.os-a.skole.hr", "os-a.skole.hr", False),  # tenant hosts match exactly
    ],
)
def test_domain_matches_org_on_shared_hosts(domain, key, expected):
    assert domain_matches_org(domain, key) is expected


def test_site_key_and_mail_domain_agree_for_greek_schools():
    key = site_key("http://nip-mantoul.thess.sch.gr/index.php/epikoinonia")
    assert key == "nip-mantoul.thess.sch.gr"
    assert classify_email("mail@nip-mantoul.thess.sch.gr", key).domain_matches_org
    other = site_key("http://1dim-volou.mag.sch.gr")
    assert not classify_email("mail@nip-mantoul.thess.sch.gr", other).domain_matches_org


@pytest.mark.parametrize(
    "domain",
    [
        "edu.mon.bg", "sch.gr", "nip-mantoul.thess.sch.gr", "skole.hr", "os-test.skole.hr",
        "isjalba.ro", "s3.ismb.ro", "isj.sv.edu.ro", "a.syzefxis.gov.gr", "kep.gov.gr",
    ],
)  # fmt: skip
def test_never_derive_on_shared_institutional(domain):
    assert not can_derive(domain)
    assert candidates("Ivan", "Petrov", domain) == []
    assert candidates("Борислав", "Стойчев", domain, lang="bg") == []


def test_no_derive_suffixes_cover_the_registry():
    assert "skole.hr" in NO_DERIVE_SUFFIXES
    assert set(SHARED_INSTITUTIONAL_DOMAINS) <= set(NO_DERIVE_SUFFIXES)


def test_patterns_are_never_learned_across_shared_or_freemail_domains():
    staff = [
        ("Иван Петров", "ivan.petrov@edu.mon.bg"),
        ("Мария Иванова", "maria.ivanova@edu.mon.bg"),
        ("Ion Popescu", "ion.popescu@isjalba.ro"),
        ("Ivana Horvat", "ivana.horvat@skole.hr"),
        ("Ana Kovač", "ana.kovac@gmail.com"),
    ]
    assert infer_pattern(staff) is None
    assert infer_pattern(staff, domain="edu.mon.bg") is None
    assert infer_pattern(staff, domain="skole.hr") is None
    # an own domain among them still learns from its own pairs only
    mixed = [*staff, ("Петър Георгиев", "p.georgiev@muzei-plovdiv.bg")]
    assert infer_pattern(mixed, lang="bg") == ("f.last", 1)
