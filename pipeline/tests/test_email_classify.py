"""Email classification: free-mail domains, role mailboxes, personal vs org addresses."""

from __future__ import annotations

import pytest

from bizhack.email.classify import (
    FREEMAIL_DOMAINS,
    ROLE_LOCALPARTS,
    classify_email,
    domain_matches_org,
    is_freemail_domain,
    is_role_localpart,
)


@pytest.mark.parametrize(
    ("email", "site_key", "people", "expected"),
    [
        ("ivana.horvat@gmail.com", None, ["Ivana Horvat"], "personal_freemail"),
        ("udruga.sport@gmail.com", None, None, "org_freemail"),
        ("info@muzej.hr", "muzej.hr", None, "role"),
        ("marko.markovic@muzej.hr", "muzej.hr", None, "personal_work"),
        ("marko.markovic@muzej.hr", "muzej.hr", ["Marko Marković"], "personal_work"),
        ("ivana.horvat@gmail.com", None, None, "personal_freemail"),  # name-shaped, no org words
        ("muzejsplit@gmail.com", None, None, "org_freemail"),
        ("kud.zora@gmail.com", None, None, "org_freemail"),
        ("os.vuk.karadzic@gmail.com", None, None, "org_freemail"),
        ("djecjivrtic.sunce@yahoo.com", None, None, "org_freemail"),
        ("info.udruga@t-com.hr", None, None, "org_freemail"),
        ("ivana.mladic@gmail.com", None, None, "personal_freemail"),  # 'mladi' inside a surname is not an org
        ("ured@os-test.skole.hr", "os-test.skole.hr", ["Ivana Horvat"], "role"),
        ("ravnatelj@os-test.skole.hr", "os-test.skole.hr", ["Ivana Horvat"], "role"),
        ("tajnistvo1@muzej.hr", None, None, "role"),
        ("info.zagreb@muzej.hr", None, None, "role"),
        ("ured-ravnatelja@muzej.hr", None, None, "role"),
        ("galerija@muzej.hr", None, None, "role"),
        ("ihorvat@muzej.hr", None, ["Ivana Horvat"], "personal_work"),
        ("dorde.duric@skola.rs", None, ["Đorđe Đurić"], "personal_work"),
        ("zora@gmail.com", None, None, "org_freemail"),  # single unknown token: org's generic box
        ("ivana.horvat@zg.t-com.hr", None, None, "personal_freemail"),
    ],
)
def test_classify_email(email, site_key, people, expected):
    assert classify_email(email, site_key, people).email_class == expected


def test_classification_flags():
    c = classify_email("Ivana.Horvat@gmail.com", "muzej.hr", ["Ivana Horvat"])
    assert (c.is_freemail, c.domain_matches_org, c.person) == (True, False, "Ivana Horvat")
    w = classify_email("info@mail.muzej.hr", "muzej.hr")
    assert (w.email_class, w.is_freemail, w.domain_matches_org, w.is_role) == ("role", False, True, True)
    other = classify_email("info@drugi.hr", "muzej.hr")
    assert other.domain_matches_org is False
    assert classify_email("info@muzej.hr").domain_matches_org is False


def test_org_name_marks_freemail_as_org():
    plain = classify_email("zora.split@gmail.com")
    with_org = classify_email("zora.split@gmail.com", org_name='KUD "Zora" Split')
    assert (plain.email_class, with_org.email_class) == ("personal_freemail", "org_freemail")


def test_person_named_like_a_role_word_does_not_personalise_role_box():
    assert classify_email("info@muzej.hr", None, ["Info Horvat"]).email_class == "role"


@pytest.mark.parametrize(
    ("domain", "expected"),
    [
        ("gmail.com", True),
        ("GMAIL.COM", True),
        ("googlemail.com", True),
        ("gmx.de", True),
        ("gmx.at", True),
        ("yandex.ru", True),
        ("yahoo.fr", True),
        ("t-com.hr", True),
        ("zg.t-com.hr", True),
        ("email.t-com.hr", True),
        ("open.telekom.rs", True),
        ("telekom.rs", False),  # operator's corporate domain, not consumer mail
        ("t-com.me", True),
        ("bih.net.ba", True),
        ("siol.net", True),
        ("abv.bg", True),
        ("eunet.rs", True),
        ("muzej.hr", False),
        ("skole.hr", False),
        ("not a domain", False),
    ],
)
def test_is_freemail_domain(domain, expected):
    assert is_freemail_domain(domain) is expected


def test_lexicon_contents():
    assert {"gmail.com", "outlook.com", "net.hr", "sbb.rs", "proton.me"} <= FREEMAIL_DOMAINS
    assert {
        "info",
        "ured",
        "tajnistvo",
        "ravnatelj",
        "dogadjaji",
        "booking",
        "kancelarija",
    } <= ROLE_LOCALPARTS


@pytest.mark.parametrize(
    ("local", "expected"),
    [
        ("info", True),
        ("Info2", True),
        ("hello", True),
        ("pr", True),
        ("ured.ravnatelja", True),
        ("prodaja-zg", True),
        ("ivana.horvat", False),
        ("hi.horvat", False),  # 2-letter role words only count as the whole local part
        ("tim", False),
        ("", False),
    ],
)
def test_is_role_localpart(local, expected):
    assert is_role_localpart(local) is expected


@pytest.mark.parametrize(
    ("domain", "key", "expected"),
    [
        ("muzej.hr", "muzej.hr", True),
        ("mail.muzej.hr", "muzej.hr", True),
        ("muzej.hr", "mail.muzej.hr", False),
        ("os-a.skole.hr", "os-a.skole.hr", True),
        ("skole.hr", "os-a.skole.hr", False),
        ("музеј.срб", "xn--e1ado2a4h.xn--90a3ac", True),
        ("gmail.com", "sites.google.com/view/klub", False),
        ("muzej.hr", None, False),
    ],
)
def test_domain_matches_org(domain, key, expected):
    assert domain_matches_org(domain, key) is expected
