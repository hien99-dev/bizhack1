"""S5 extraction on fictional Serbian pages (Latin, Cyrillic, windows-1250), sitemaps and robots."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from bizhack.crawl import (
    canonical_url,
    extract_page,
    headings_from_markdown,
    jsonld_events,
    parse_jsonld_blocks,
    parse_robots,
    parse_sitemap,
    pick_child_sitemap,
)
from bizhack.crawl.fetch import decode_body

FIX = Path(__file__).parent / "fixtures" / "crawl"
TODAY = date(2026, 11, 26)


def _page(name: str, url: str):
    return extract_page((FIX / name).read_text(encoding="utf-8"), url, region="RS", ref_date=TODAY)


def test_home_page_latin_extracts_text_contacts_ids_and_socials() -> None:
    ex = _page("zeka/home.html", "https://igraonica-zeka.rs/")
    assert ex.lang == "sr"
    assert ex.script == "Latn"
    assert ex.title and ex.title.startswith("Igraonica Zeka")
    assert ex.headings[:2] == ["Igraonica Zeka – mesto za igru u Novom Sadu", "Proslava dečjih rođendana"]
    assert "Organizujemo dečje rođendane uz animatore" in ex.text
    assert "# Igraonica Zeka" in ex.text  # headings are kept as markdown lines in the stored text
    assert "dataLayer" not in ex.text  # scripts never leak into text
    assert ex.emails == ["info@igraonica-zeka.rs"]
    assert ex.phones == ["+381214567890", "+381645551234"]  # tel: link first, then text
    assert ("RS_PIB", "108456326") in ex.registry_ids and ("RS_MB", "21087653") in ex.registry_ids
    socials = {(s.platform, s.handle) for s in ex.socials}
    assert socials == {
        ("instagram", "igraonica.zeka"),
        ("facebook", "igraonicazekans"),
    }  # sharer links dropped
    assert not ex.render_needed
    assert len(ex.content_hash) == 64
    links = dict(ex.links)
    assert links["https://igraonica-zeka.rs/kontakt"] == "Kontakt"
    assert links["https://www.instagram.com/igraonica.zeka/"] == "Instagram"  # anchor from <img alt>


def test_cyrillic_events_page_jsonld_events_and_dates() -> None:
    ex = _page("zeka/radionice.html", "https://igraonica-zeka.rs/radionice")
    assert ex.script == "Cyrl"
    assert "креативне радионице за децу" in ex.text
    assert [(e.type, e.start_date) for e in ex.events] == [
        ("ChildrensEvent", date(2026, 11, 28)),
        ("Event", date(2026, 12, 27)),
    ]
    assert ex.events[0].location == "Играоница Зека, Нови Сад"
    assert ex.events[0].render().startswith("2026-11-28: Радионица прављења слајма @ Играоница Зека")
    assert date(2026, 12, 27) in ex.dates and date(2026, 11, 28) in ex.dates


def test_contact_page_deobfuscated_email_and_no_markdown_escapes() -> None:
    ex = _page("zeka/kontakt.html", "https://igraonica-zeka.rs/kontakt")
    assert ex.emails == ["milica.jovanovic@igraonica-zeka.rs", "info@igraonica-zeka.rs"]
    assert "info [at] igraonica-zeka [dot] rs" in ex.text  # no '\[' escapes from markdown output
    assert "Vlasnica igraonice: Milica Jovanović" in ex.text
    assert not ex.render_needed  # short, but not a JS app


def test_windows_1250_page_decodes_from_meta_charset() -> None:
    html = decode_body((FIX / "dunav" / "home.html").read_bytes(), None)
    ex = extract_page(html, "https://hoteldunavskicvet.rs/", region="RS", ref_date=TODAY)
    assert "Porodične sobe imaju bračni krevet" in ex.text
    assert "Hotel Dunavski Cvet ****" in ex.text
    assert ex.emails == ["recepcija@hoteldunavskicvet.rs"]
    assert ex.phones == ["+38121456789"]


def test_js_only_page_needs_render() -> None:
    ex = _page("spa.html", "https://balon.rs/")
    assert ex.render_needed
    assert ex.visible_len < 100
    # the <title> is all such a page says without rendering; it is kept as the page text
    assert ex.text.startswith("# Rođendaonica Balon")


def test_js_only_page_keeps_title_and_meta_description() -> None:
    """Vite/React sites (empty #root) only describe themselves in <head>: the title and the meta /
    Open Graph descriptions (deduplicated) become the page text, so S6/S7 can quote them."""
    ex = _page("spa_meta.html", "https://tri-mala-cudovista.rs/")
    assert ex.render_needed
    assert ex.text.splitlines() == [
        "# Tri Mala Čudovišta | Rodjendaonica Novi Sad",
        "Tri Mala Čudovišta – rodjendaonica i igraonica u Novom Sadu. Proslave za decu uzrasta 1-9 "
        "godina. Animatori, karaoke, crtanje po licu. Rezerviši termin!",
    ]
    assert ex.headings == []  # rendered headings only; the title line is a text heading


def test_head_block_only_for_thin_pages() -> None:
    long_body = "<p>" + "Igraonica za decu sa animatorima i radionicama svake subote. " * 10 + "</p>"
    html = (
        '<html><head><title>Igraonica Zeka</title><meta name="description" content="Opis sajta">'
        f"</head><body>{long_body}</body></html>"
    )
    ex = extract_page(html, "https://zeka.rs/", region="RS", ref_date=TODAY)
    assert not ex.text.startswith("#") and "Opis sajta" not in ex.text


def test_decode_body_prefers_header_then_meta_then_utf8_then_cp1250() -> None:
    assert decode_body("čšž".encode(), None) == "čšž"
    assert decode_body("Porodične sobe".encode("cp1250"), None) == "Porodične sobe"  # invalid UTF-8
    assert decode_body("čšž".encode("cp1250"), "windows-1250") == "čšž"
    assert decode_body(b"abc", "no-such-charset") == "abc"


@pytest.mark.parametrize(
    ("url", "canon"),
    [
        ("http://www.Igraonica-Zeka.rs/Radionice/", "https://igraonica-zeka.rs/Radionice"),
        ("https://igraonica-zeka.rs", "https://igraonica-zeka.rs/"),
        ("https://x.rs/a?utm_source=fb&b=2&a=1#top", "https://x.rs/a?a=1&b=2"),
        ("https://x.rs:8443//a//b", "https://x.rs:8443/a/b"),
        ("x.rs/kontakt", "https://x.rs/kontakt"),
    ],
)
def test_canonical_url(url: str, canon: str) -> None:
    assert canonical_url(url) == canon


def test_jsonld_graph_nesting_and_bad_blocks() -> None:
    nodes = parse_jsonld_blocks(
        [
            '{"@graph": [{"@type": "Organization", "sameAs": "https://instagram.com/x"},'
            ' {"@type": ["Event", "Thing"], "name": "Maskenbal", "startDate": "2027-02-14"}]}',
            "{not json",
            '<!-- {"@type": "SocialEvent", "name": "Porodični dan", "startDate": "bad"} -->',
        ]
    )
    events = jsonld_events(nodes)
    assert [(e.name, e.start_date) for e in events] == [
        ("Maskenbal", date(2027, 2, 14)),
        ("Porodični dan", None),
    ]


def test_headings_from_markdown() -> None:
    assert headings_from_markdown("# A\ntext\n## B ##\n#not\n   ### C") == ["A", "B", "C"]


def test_parse_sitemap_urlset_and_index() -> None:
    sm = parse_sitemap((FIX / "zeka" / "sitemap.xml").read_text())
    assert ("https://igraonica-zeka.rs/radionice", "2026-11-21T10:00:00+01:00") in sm.urls
    assert ("https://igraonica-zeka.rs/blog/kako-odabrati-poklon?utm_source=x&a=1", None) in sm.urls
    assert not sm.is_index
    index = parse_sitemap(
        "<sitemapindex><sitemap><loc>https://a.rs/post_tag-sitemap.xml</loc></sitemap>"
        "<sitemap><loc>https://a.rs/post-sitemap.xml</loc></sitemap>"
        "<sitemap><loc><![CDATA[https://a.rs/page-sitemap.xml]]></loc></sitemap></sitemapindex>"
    )
    assert index.is_index
    assert pick_child_sitemap(index.children) == "https://a.rs/page-sitemap.xml"
    assert parse_sitemap("<html>not a sitemap</html>").urls == []


def test_parse_robots() -> None:
    rules = parse_robots((FIX / "zeka" / "robots.txt").read_text())
    assert rules.sitemaps == ["https://igraonica-zeka.rs/sitemap.xml"]
    assert rules.can_fetch("https://igraonica-zeka.rs/kontakt")
    assert not rules.can_fetch("https://igraonica-zeka.rs/galerija")
    assert not rules.can_fetch("https://igraonica-zeka.rs/admin/kalendar")
    own = parse_robots((FIX / "dunav" / "robots.txt").read_text())
    assert not own.can_fetch("https://hoteldunavskicvet.rs/restoran")  # rule for our UA token
    assert own.can_fetch("https://hoteldunavskicvet.rs/sobe")
