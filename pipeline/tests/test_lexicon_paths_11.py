"""Path / menu hints for bg, el, ro, hu, sq, sl and mk slugs, including percent-encoded Cyrillic, Greek
and Romanian (comma-below and cedilla) paths, which pages.py decodes before matching."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import cache
from urllib.parse import quote

import pytest

from bizhack.lexicon import PathLexicon, default_lexicon_dir, load_paths, score_url, select_pages

NOW = datetime(2026, 11, 25, tzinfo=UTC)


@cache
def _paths() -> PathLexicon:
    return load_paths(default_lexicon_dir() / "paths.yaml")


@pytest.mark.parametrize(
    ("text", "categories"),
    [
        # bg
        ("/събития/", {"events"}),
        ("/sabitiya", {"events"}),
        ("/za-detsa/", {"kids"}),
        ("/за-деца/", {"kids"}),
        ("/контакти", {"contact"}),
        ("/екип", {"people"}),
        ("/ръководство", {"people"}),
        ("/nastoyatelstvo", {"people"}),
        ("/za-nas", {"about"}),
        ("/новини", {"news"}),
        ("/профил-на-купувача", {"junk"}),
        ("/profil-na-kupuvacha/", {"junk"}),
        # el
        ("/εκδηλώσεις/", {"events"}),
        ("/ekdiloseis", {"events"}),
        ("/ekdhlwseis", {"events"}),
        ("/draseis", {"events"}),
        ("/gia-paidia", {"kids"}),
        ("/epikoinonia", {"contact"}),
        ("/επικοινωνία", {"contact"}),
        ("/dioikisi", {"people"}),
        ("/prosopiko", {"people"}),
        ("/schetika", {"about"}),
        ("/sxetika", {"about"}),
        ("/nea", {"news"}),
        # ro / hu
        ("/evenimente/", {"events"}),
        ("/activitati-pentru-copii", {"events", "kids"}),
        ("/echipa", {"people"}),
        ("/conducere", {"people"}),
        ("/informatii-de-interes-public", {"people"}),
        ("/despre-noi", {"about"}),
        ("/noutati", {"news"}),
        ("/achizitii-publice", {"junk"}),
        ("/programok", {"events"}),
        ("/gyerekeknek", {"kids"}),
        # sq / sl / mk
        ("/ngjarje", {"events"}),
        ("/kontakt", {"contact"}),
        ("/stafi", {"people"}),
        ("/dogodki", {"events"}),
        ("/prireditve", {"events"}),
        ("/napovednik", {"events"}),
        ("/ekipa", {"people"}),
        ("/настани", {"events"}),
        ("/тим", {"people"}),
    ],
)
def test_new_path_terms(text: str, categories: set[str]) -> None:
    assert _paths().categories_in(text) == categories


@pytest.mark.parametrize(
    ("slug", "kind"),
    [
        ("събития", "events"),  # bg
        ("за-деца", "events"),  # kids pages are 'events' kind
        ("контакти", "contact"),
        ("εκδηλώσεις", "events"),  # el
        ("επικοινωνία", "contact"),
        ("διοίκηση", "team"),
        ("activități-pentru-copii", "events"),  # ro comma-below ț
        ("activităţi", "events"),  # ro cedilla ţ
        ("настани", "events"),  # mk
    ],
)
def test_percent_encoded_slugs_are_decoded(slug: str, kind: str) -> None:
    url = f"https://example.org/{quote(slug)}/"
    assert "%" in url
    sc = score_url(url, None, _paths())
    assert sc.kind == kind and sc.score > 0, url


def test_menu_labels_as_anchor_text() -> None:
    p = _paths()
    labels = [
        ("Εκδηλώσεις", "events"), ("Επικοινωνία", "contact"), ("Διοίκηση", "team"), ("Събития", "events"),
        ("Екип", "team"), ("Evenimente", "events"), ("Echipa", "team"), ("Despre noi", "about"),
        ("Ngjarje", "events"), ("Dogodki", "events"),
    ]  # fmt: skip
    for anchor, kind in labels:
        assert score_url("https://example.org/?p=7", anchor, p).kind == kind, anchor


def test_junk_beats_people_and_existing_guards_hold() -> None:
    p = _paths()
    assert score_url("https://muzei.bg/profil-na-kupuvacha/", None, p).score < 0
    assert score_url("https://scoala.ro/achizitii-publice/", None, p).score < 0
    assert p.categories_in("/настани/детски") == {"events"}  # seed expectation unchanged
    assert p.categories_in("/timetable") == set()
    assert p.categories_in("/campaign") == set()
    assert p.categories_in("/partizan") == set()


def test_select_pages_on_a_greek_site() -> None:
    home = "https://www.dimos-example.gr/"
    candidates = [
        ("/ekdiloseis/", "Εκδηλώσεις", None),
        (f"/{quote('επικοινωνία')}/", "Επικοινωνία", None),
        ("/dioikisi/", "Διοίκηση", None),
        ("/fotografies/", "Φωτογραφίες", None),
        ("/diagonismoi/", "Διαγωνισμοί", None),
    ]
    pages = select_pages(home, candidates, _paths(), max_pages=5, now=NOW)
    assert [p.kind for p in pages] == ["events", "contact", "team"]


def test_select_pages_on_a_bulgarian_chitalishte_site() -> None:
    home = "https://chitalishte-example.bg/"
    candidates = [
        (f"/{quote('събития')}/", "Събития", None),
        (f"/{quote('школи')}/", "Школи", None),
        ("/kontakti/", "Контакти", None),
        (f"/{quote('профил-на-купувача')}/", "Профил на купувача", None),
    ]
    pages = select_pages(home, candidates, _paths(), max_pages=5, now=NOW)
    assert {p.kind for p in pages} == {"events", "contact"}
    assert not any("%D0%BF%D1%80%D0%BE%D1%84" in p.url for p in pages)
