"""Email extraction (obfuscations, HTML, IDN, junk) and email-to-person linking."""

from __future__ import annotations

import pytest

from bizhack.email.extract import decode_cfemail, extract_emails, link_email_to_names, normalise_email


def _cf_token(email: str, key: int = 0x5A) -> str:
    return (bytes([key]) + bytes(b ^ key for b in email.encode())).hex()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pišite na ime [at] domena [dot] hr ili nazovite", ["ime@domena.hr"]),
        ("ime(at)domena.rs", ["ime@domena.rs"]),
        ("ime @ domena . me", ["ime@domena.me"]),
        ("ime[et]domena.hr", ["ime@domena.hr"]),
        ("ime {at} domena {dot} hr", ["ime@domena.hr"]),
        ("ime (at) domena (točka) hr", ["ime@domena.hr"]),
        ("ime [@] domena [.] ba", ["ime@domena.ba"]),
        ("ime at domena dot hr", ["ime@domena.hr"]),
        ("Kontakt: office [at] skola . rs", ["office@skola.rs"]),
        ("kontakt: info&#64;muzej.hr.", ["info@muzej.hr"]),
        ("info&#x40;muzej&#46;hr", ["info@muzej.hr"]),
        ("info&amp;#64;muzej.hr", ["info@muzej.hr"]),
        ("info&commat;muzej.hr", ["info@muzej.hr"]),
        (r"var e = 'info@muzej.hr';", ["info@muzej.hr"]),
        ("ime＠domena．hr", ["ime@domena.hr"]),
        ("ime\u200b@domena.hr", ["ime@domena.hr"]),
    ],
)
def test_obfuscations(text, expected):
    assert extract_emails(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('<a href="mailto:Ivana.Horvat%40muzej.hr?subject=Upit">pišite nam</a>', ["ivana.horvat@muzej.hr"]),
        ('<a href="mailto:info&#64;muzej.hr">E-pošta</a>', ["info@muzej.hr"]),
        ("mailto:a@muzej.hr,b@muzej.hr", ["a@muzej.hr", "b@muzej.hr"]),
        ("info<span>@</span>muzej<span>.</span>hr", ["info@muzej.hr"]),
        ("<td>ivana@muzej.hr</td><td>marko@muzej.hr</td>", ["ivana@muzej.hr", "marko@muzej.hr"]),
        ("Ivana Horvat <ivana@muzej.hr>", ["ivana@muzej.hr"]),
        ("&lt;ivana@muzej.hr&gt;", ["ivana@muzej.hr"]),
    ],
)
def test_html_and_mailto(text, expected):
    assert extract_emails(text) == expected


def test_cloudflare_email_protection():
    token = _cf_token("ured@os-test.skole.hr")
    assert decode_cfemail(token) == "ured@os-test.skole.hr"
    html = f'<span class="__cf_email__" data-cfemail="{token}">[email&#160;protected]</span>'
    assert extract_emails(html) == ["ured@os-test.skole.hr"]
    link = f'<a href="/cdn-cgi/l/email-protection#{_cf_token("info@muzej.hr")}">x</a>'
    assert extract_emails(link) == ["info@muzej.hr"]
    assert decode_cfemail("zz") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("info@muzej.hr. Radno vrijeme 9-17", ["info@muzej.hr"]),
        ("(info@muzej.hr), ured@muzej.hr;", ["info@muzej.hr", "ured@muzej.hr"]),
        ("info@muzej.hrTel: 01 234 567", ["info@muzej.hr"]),
        ("info@muzej.hr.Radno vrijeme", ["info@muzej.hr"]),
        ("info@muzej.hrТелефон: 011 123", ["info@muzej.hr"]),
        ("Tel: 0912345678info@muzej.hr", ["info@muzej.hr"]),
        ("Е-пошта: kancelarija@skola.edu.rs", ["kancelarija@skola.edu.rs"]),
    ],
)
def test_trailing_and_glued_text(text, expected):
    assert extract_emails(text) == expected


def test_lowercase_and_dedupe_preserving_order():
    text = "INFO@MUZEJ.HR, ured@muzej.hr, info@muzej.hr, Ured@Muzej.hr"
    assert extract_emails(text) == ["info@muzej.hr", "ured@muzej.hr"]


def test_idn_domains_become_punycode():
    assert extract_emails("kontakt@музеј.срб") == ["kontakt@xn--e1ado2a4h.xn--90a3ac"]
    assert extract_emails("ured@škola.hr") == ["ured@xn--kola-f6a.hr"]


@pytest.mark.parametrize(
    "text",
    [
        "logo@2x.png icon@3x.webp sprite@2x.jpg banner@1.5x.svg",
        "Pratite nas @muzej.zagreb",
        "8f2b9c4d1e0a7f6b5c4d3e2f1a0b9c8d@o123.ingest.sentry.io",
        "user@example.com",
        "ime@domena",
        "ime@localhost",
        "a..b@muzej.hr",
        "Sastanak u 10 at the office",
        "",
    ],
)
def test_rejects_junk(text):
    assert extract_emails(text) == []


def test_normalise_email():
    assert normalise_email("  Ivana.Horvat@Muzej.HR ") == "ivana.horvat@muzej.hr"
    assert normalise_email("ivana@muzej.hr.") == "ivana@muzej.hr"
    assert normalise_email("not an email") is None
    assert normalise_email("x@2x.png") is None


@pytest.mark.parametrize(
    ("email", "people", "expected"),
    [
        ("ivana.horvat@muzej.hr", ["Marko Marković", "Ivana Horvat"], "Ivana Horvat"),
        ("ihorvat@muzej.hr", ["Ivana Horvat", "Ivana Kovač"], "Ivana Horvat"),
        ("horvat.ivana@muzej.hr", ["Ivana Horvat"], "Ivana Horvat"),
        ("djordje.djuric@skola.rs", ["Ђорђе Ђурић"], "Ђорђе Ђурић"),
        ("dorde.duric@skola.rs", ["Ana Horvat", "Đorđe Đurić"], "Đorđe Đurić"),
        ("markovic@muzej.hr", ["Marko Marković", "Ivana Horvat"], "Marko Marković"),
        ("marko@muzej.hr", ["Marko Marković", "Ivana Horvat"], "Marko Marković"),
        ("ivana@muzej.hr", ["Ivana Horvat", "Ivana Kovač"], None),  # ambiguous first name
        ("info@muzej.hr", ["Ivana Horvat"], None),
        ("ivona.horvatic@muzej.hr", ["Ivo Horvat"], None),  # no substring matches
        ("gjorgji.tsvetkovski@muzej.mk", ["Ѓорѓи Цветковски"], "Ѓорѓи Цветковски"),
        (
            "ivana.horvat@muzej.hr",
            ["dr. sc. Ivana Horvat, ravnateljica"],
            "dr. sc. Ivana Horvat, ravnateljica",
        ),
        ("ivana.horvat@muzej.hr", [], None),
    ],
)
def test_link_email_to_names(email, people, expected):
    assert link_email_to_names(email, people) == expected
