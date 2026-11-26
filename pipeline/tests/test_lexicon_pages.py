"""URL scoring and page selection from the path lexicon."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import cache

from bizhack.lexicon import (
    PathLexicon,
    default_lexicon_dir,
    load_paths,
    parse_lastmod,
    score_url,
    select_pages,
)

NOW = datetime(2026, 11, 25, tzinfo=UTC)
HOME = "https://www.dkc-example.rs/"


@cache
def _paths() -> PathLexicon:
    return load_paths(default_lexicon_dir() / "paths.yaml")


def test_prefers_events_and_contact_over_gallery() -> None:
    candidates = [
        ("/galerija/", "Galerija", None),
        ("/dogadjaji/", "Događaji", None),
        ("/kontakt/", "Kontakt", None),
        ("/fotogalerija/2019/", "Foto", None),
    ]
    pages = select_pages(HOME, candidates, _paths(), max_pages=5, now=NOW)
    urls = [p.url for p in pages]
    assert urls[:2] == ["https://www.dkc-example.rs/dogadjaji/", "https://www.dkc-example.rs/kontakt/"]
    assert not any("galerija" in u for u in urls)
    assert (
        score_url(HOME + "dogadjaji/", "", _paths()).score > score_url(HOME + "galerija/", "", _paths()).score
    )
    assert (
        score_url(HOME + "kontakt/", "", _paths()).score > score_url(HOME + "galerija/", "", _paths()).score
    )
    assert [p.kind for p in pages] == ["events", "contact"]


def test_percent_encoded_cyrillic_path() -> None:
    url = "https://muzej.mk/%D0%BD%D0%B0%D1%81%D1%82%D0%B0%D0%BD%D0%B8/"  # /настани/
    sc = score_url(url, None, _paths())
    assert sc.kind == "events" and sc.score > 0
    sr = "https://muzej.rs/%D0%B4%D0%BE%D0%B3%D0%B0%D1%92%D0%B0%D1%98%D0%B8"  # /догађаји
    assert score_url(sr, None, _paths()).kind == "events"


def test_anchor_text_counts_for_opaque_urls() -> None:
    pages = select_pages(
        HOME, [("/?page_id=42", "Dešavanja", None), ("/?page_id=7", "Naslovna", None)], _paths()
    )
    assert [p.url for p in pages] == ["https://www.dkc-example.rs/?page_id=42"]


def test_same_site_only_and_relative_resolution() -> None:
    candidates = [
        ("https://facebook.com/dkc/events", "Events", None),
        ("https://other-site.rs/dogadjaji/", "Događaji", None),
        ("https://program.dkc-example.rs/radionice/", "Radionice", None),
        ("o-nama", "O nama", None),
        ("mailto:info@dkc-example.rs", "Kontakt", None),
    ]
    urls = {p.url for p in select_pages(HOME, candidates, _paths(), now=NOW)}
    assert urls == {"https://program.dkc-example.rs/radionice/", "https://www.dkc-example.rs/o-nama"}


def test_homepage_fragments_and_duplicates() -> None:
    candidates = [
        ("https://dkc-example.rs", "Početna", None),
        ("/#program", "Program", None),
        ("/kontakt", "Kontakt", None),
        ("/kontakt/#mapa", "Pišite nam", None),
        ("http://www.dkc-example.rs/kontakt/", "Contact", None),
    ]
    pages = select_pages("dkc-example.rs", candidates, _paths(), now=NOW)
    assert [p.kind for p in pages] == ["contact"]


def test_recent_lastmod_preferred() -> None:
    candidates = [
        ("/dogadjaji/stari-program", "", "2021-03-01"),
        ("/dogadjaji/novi-program", "", "2026-11-01T10:00:00Z"),
        ("/dogadjaji/bez-datuma", "", None),
    ]
    pages = select_pages(HOME, candidates, _paths(), max_pages=3, now=NOW)
    assert pages[0].url.endswith("novi-program")
    assert pages[0].lastmod == datetime(2026, 11, 1, 10, tzinfo=UTC)


def test_excluded_extensions_and_junk() -> None:
    assert score_url(HOME + "dogadjaji/plakat.jpg", "", _paths()).score < 0
    assert score_url(HOME + "dokumenti/plan.pdf", "Program rada", _paths()).score < 0
    assert score_url(HOME + "wp-login.php", "", _paths()).score < 0
    assert select_pages(HOME, [("/dogadjaji/plakat.jpg", "Događaji", None)], _paths()) == []


def test_kind_diversity_and_max_pages() -> None:
    events = [(f"/dogadjaji/dogadjaj-{i}", "", "2026-11-20") for i in range(10)]
    candidates = [*events, ("/uprava", "Uprava", None), ("/kontakt", "", None), ("/o-nama", "", None)]
    pages = select_pages(HOME, candidates, _paths(), max_pages=5, now=NOW)
    assert len(pages) == 5
    assert {p.kind for p in pages} == {"events", "team", "contact", "about"}


def test_depth_penalty_and_language_prefix() -> None:
    a = score_url(HOME + "sr/dogadjaji/", "", _paths()).score
    b = score_url(HOME + "dogadjaji/", "", _paths()).score
    c = score_url(HOME + "dogadjaji/2024/10/neki-dogadjaj", "", _paths()).score
    assert a == b > c > 0


def test_parse_lastmod_variants() -> None:
    assert parse_lastmod("2026-01-02") == datetime(2026, 1, 2, tzinfo=UTC)
    assert parse_lastmod("not a date") is None
    assert parse_lastmod(None) is None


def test_non_website_home_returns_nothing() -> None:
    assert select_pages("https://www.facebook.com/dkc", [("/events", "Events", None)], _paths()) == []
