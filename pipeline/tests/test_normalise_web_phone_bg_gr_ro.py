"""Phones and shared hosts for Bulgaria, Greece and Romania."""

from __future__ import annotations

import pytest

from bizhack.normalise import SHARED_HOSTS, TARGET_REGIONS, find_phones, is_shared_host, site_key, to_e164


def test_target_regions_cover_all_eleven_packs() -> None:
    assert {"RS", "HR", "BA", "ME", "MK", "SI", "AL", "XK", "BG", "GR", "RO"} == TARGET_REGIONS


@pytest.mark.parametrize(
    ("raw", "region", "expected"),
    [
        ("+359 88 123 4567", None, "+359881234567"),
        ("0887 123 456", "BG", "+359887123456"),
        ("02 987 6543", "BG", "+35929876543"),  # Sofia
        ("032 123 456", "BG", "+35932123456"),  # Plovdiv
        ("210 1234567", "GR", "+302101234567"),  # Athens: no trunk prefix
        ("210-123 4567", "GR", "+302101234567"),
        ("0030 210 1234567", "GR", "+302101234567"),
        ("(+30) 694 123 4567", None, "+306941234567"),
        ("0722 123 456", "RO", "+40722123456"),
        ("021 312 3456", "RO", "+40213123456"),  # Bucharest
        ("+40 264 123 456", None, "+40264123456"),
    ],
)
def test_to_e164_bg_gr_ro(raw: str, region: str | None, expected: str) -> None:
    assert to_e164(raw, region) == expected


def test_find_phones_register_style_lists() -> None:
    text = "тел.: 053965215; 0899391102, 0899374510"
    assert find_phones(text, "BG") == ["+35953965215", "+359899391102", "+359899374510"]
    assert find_phones("Τηλ. 210 1234567, Κιν. 694 123 4567", "GR") == ["+302101234567", "+306941234567"]


@pytest.mark.parametrize(
    ("url", "key"),
    [
        # Greek public schools: one subdomain per unit under sch.gr
        ("http://nip-mantoul.thess.sch.gr/", "nip-mantoul.thess.sch.gr"),
        ("http://2gym-perist.att.sch.gr/index.php/contact", "2gym-perist.att.sch.gr"),
        ("https://www.sch.gr/", "sch.gr"),
        ("https://blogs.sch.gr/2gymperist/2026/12/xmas/", "blogs.sch.gr/2gymperist"),
        ("https://blogs.sch.gr/", "blogs.sch.gr"),
        ("https://dimos-athinaion.gov.gr/x", "dimos-athinaion.gov.gr"),  # gov.gr is a public suffix
        ("https://ath.forthnet.gr/~user", "ath.forthnet.gr"),
        # Bulgaria: edu.mon.bg sits below the registrable domain mon.bg
        ("https://info-2208075.edu.mon.bg/", "info-2208075.edu.mon.bg"),
        ("https://edu.mon.bg/", "edu.mon.bg"),
        ("https://www.mon.bg/bg/100", "mon.bg"),
        ("https://chitalishte.blog.bg/", "chitalishte.blog.bg"),
        # Romania: county school-inspectorate domains shared by every school
        ("https://scoala1abrud.isjalba.ro/", "scoala1abrud.isjalba.ro"),
        ("https://isj.sv.edu.ro/", "isj.sv.edu.ro"),
        ("https://www.edu.ro/", "edu.ro"),
        ("https://s3.ismb.ro/", "s3.ismb.ro"),
        ("https://www.muzeulsatului.ro/program", "muzeulsatului.ro"),
    ],
)
def test_site_key_shared_hosts(url: str, key: str) -> None:
    assert site_key(url) == key


def test_two_greek_schools_never_collide() -> None:
    assert site_key("http://dim-a.att.sch.gr") != site_key("http://dim-b.att.sch.gr")
    assert site_key("https://blogs.sch.gr/a/") != site_key("https://blogs.sch.gr/b/")


def test_shared_hosts_are_additive() -> None:
    assert {"skole.hr", "arnes.si", "wixsite.com", "sch.gr", "edu.mon.bg", "isjalba.ro"} <= SHARED_HOSTS
    assert is_shared_host("x.edu.mon.bg") and is_shared_host("edu.mon.bg")
    assert not is_shared_host("mon.bg") and not is_shared_host("example.bg")
