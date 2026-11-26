"""Condition prefilter: bands, NEG cancellation, offsets, and self-consistency of the seed lexicon."""

from __future__ import annotations

from functools import cache

import pytest

from bizhack.lexicon import (
    ConditionMatcher,
    MatchResult,
    compile_condition,
    default_lexicon_dir,
    load_condition,
)
from bizhack.lexicon.model import Condition, parse_term

COND_PATH = default_lexicon_dir() / "conditions" / "kids_family_events.yaml"


@cache
def _condition() -> Condition:
    return load_condition(COND_PATH)


@cache
def _matcher(country: str | None = None) -> ConditionMatcher:
    return ConditionMatcher(compile_condition(_condition(), country=country))


def match(text: str, country: str | None = "RS") -> MatchResult:
    return _matcher(country).match(text)


def _assert_offsets(text: str, result: MatchResult) -> None:
    for h in result.hits:
        assert h.text == text[h.start : h.end]


# --------------------------------------------------------------------------- required cases


def test_serbian_cyrillic_page_is_strong() -> None:
    text = "Креативне радионице за децу сваке суботе"
    r = match(text)
    assert r.band == "strong"
    strong = [h for h in r.hits if h.kind == "strong"]
    assert [h.text for h in strong] == ["радионице за децу"]
    _assert_offsets(text, r)


def test_croatian_programme_is_strong() -> None:
    text = "Program za djecu i obitelji, radionice"
    r = match(text, "HR")
    assert r.band == "strong"
    assert any(h.kind == "strong" and h.text == "Program za djecu" for h in r.hits)
    assert {h.text for h in r.hits if h.kind == "aud"} >= {"za djecu", "obitelji"}
    _assert_offsets(text, r)


def test_restaurant_kids_menu_is_none() -> None:
    text = "Restoran Kod Mike: domaća kuhinja, dečji meni i letnja bašta."
    r = match(text)
    assert r.band == "none"
    assert [(h.kind, h.text) for h in r.hits] == [("neg", "dečji meni")]
    assert not r.positive_hits


def test_audience_only_is_weak() -> None:
    r = match("Naš vrtić okuplja mališane iz cele opštine.")
    assert r.band == "weak"
    assert {h.kind for h in r.hits} == {"aud"}
    assert r.aud_act_pairs == []


def test_activity_only_is_weak() -> None:
    r = match("Rođendaonica Bubamara, Novi Sad")
    assert r.band == "weak"
    assert [(h.kind, h.text) for h in r.hits] == [("act", "Rođendaonica")]


def test_ascii_folded_social_text_is_strong() -> None:
    text = "radionice za decu u subotu!! #kreativno"
    r = match(text)
    assert r.band == "strong"
    assert any(h.kind == "strong" and h.text == "radionice za decu" for h in r.hits)


def test_offsets_map_back_to_original_substrings() -> None:
    text = "  ЛЕТЊИ КАМП —  за   најмлађе; Rođendaonica «Ђурђевак», dečje radionice. "
    r = match(text)
    _assert_offsets(text, r)
    texts = {(h.kind, h.text) for h in r.hits}
    assert ("act", "ЛЕТЊИ КАМП") in texts
    assert ("strong", "за   најмлађе") in texts
    assert ("act", "Rođendaonica") in texts
    assert ("act", "radionice") in texts
    # free suffix: the hit covers the whole inflected word, not just the stem
    assert ("aud", "dečje") in texts


# --------------------------------------------------------------------------- rule details


def test_aud_act_window() -> None:
    near = "Radionice " + "reč " * 10 + "za decu"
    far = "Radionice " + "reč " * 30 + "deca"
    assert match(near).band == "strong"
    r = match(far)
    assert r.band == "weak"
    assert {h.kind for h in r.hits} == {"aud", "act"}
    assert r.aud_act_pairs == []


def test_pairs_reference_nearest_partner() -> None:
    r = match("Predstava za decu. " + "x " * 40 + "Deca i roditelji dolaze na izlet.")
    pairs = {(a.text, b.text) for a, b in r.aud_act_pairs}
    assert ("Deca", "izlet") in pairs or ("roditelji", "izlet") in pairs
    assert all(a.kind == "aud" and b.kind == "act" for a, b in r.aud_act_pairs)


def test_neg_cancels_overlapping_positive_only() -> None:
    r = match("Kamping i autokamp uz more. Kamp za djecu u julu!")
    assert r.band == "strong"
    acts = [h.text for h in r.hits if h.kind == "act"]
    assert acts == ["Kamp"]  # the 'kamp' inside 'Kamping' is cancelled
    assert {h.text for h in r.hits if h.kind == "neg"} == {"Kamping", "autokamp"}


@pytest.mark.parametrize("country", ["RS", "HR", "ME"])
def test_hotel_family_rooms_are_neg(country: str) -> None:
    for text in ("Porodične sobe i apartmani", "Обитељске собе с погледом", "Rezervišite porodičnu sobu"):
        assert match(text, country).band == "none", text
    assert match("Obiteljski dan i radionice za djecu", country).band == "strong"


def test_campaign_and_december_do_not_hit() -> None:
    assert match("Kampanja traje do 15. decembra.").band == "none"
    assert match("Децембар је у знаку кампање.").band == "none"


def test_whole_word_marker_blocks_collisions() -> None:
    assert match("Detektivska agencija i deterdženti").band == "none"
    assert match("Dete je bilo srećno.").band == "weak"
    assert match("Dijetetski proizvodi", "HR").band == "none"


def test_d_mode_ascii_spelling_matches_dj_term() -> None:
    text = "Rodendani i radionice za decu"
    r = match(text)
    assert r.band == "strong"
    assert ("act", "Rodendani") in {(h.kind, h.text) for h in r.hits}


def test_multiword_terms_cross_punctuation_and_whitespace() -> None:
    r = match("Radionice,\n\n  za   decu")
    assert any(h.kind == "strong" for h in r.hits)


def test_word_start_boundary() -> None:
    # 'kamp' inside 'autokamp' / 'program' inside 'radioprogram' must not hit as ACT
    r = match("radioprogram")
    assert r.band == "none"


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("MK", "Работилници за деца секоја сабота во библиотеката"),
        ("MK", "detska pretstava vo nedela"),
        ("SI", "Ustvarjalne delavnice za otroke vsako soboto"),
        ("SI", "Pravljična ura v knjižnici"),
        ("AL", "Aktivitete për fëmijë çdo të shtunë"),
        ("XK", "punetori per femije ne qendren kulturore"),
        ("ME", "Љетњи камп за дјецу у Будви"),
        ("BA", "Pozorište za djecu, predstava u subotu"),
        ("HR", "Kinderclub und Kinderanimation im Hotel"),
    ],
)
def test_other_languages_are_strong(country: str, text: str) -> None:
    assert match(text, country).band == "strong"


def test_country_selection_limits_groups() -> None:
    text = "Delavnice za otroke"
    assert match(text, "SI").band == "strong"
    assert match(text, "RS").band == "none"


def test_empty_and_punctuation_only() -> None:
    assert match("").band == "none"
    assert match(" ,.;— ").hits == []


def test_from_file() -> None:
    m = ConditionMatcher.from_file(COND_PATH, country="HR")
    assert m.match("Obiteljski dan u muzeju").band == "strong"


# --------------------------------------------------------------------------- seed-lexicon QA


def _terms(kind: str) -> list[tuple[str, str]]:
    cond = _condition()
    return [(g, parse_term(t)[0]) for g, grp in cond.groups.items() for t in getattr(grp, kind)]


@pytest.mark.parametrize(("group", "term"), _terms("strong"))
def test_every_strong_term_alone_is_strong(group: str, term: str) -> None:
    assert match(term, None).band == "strong", (group, term)


@pytest.mark.parametrize(("group", "term"), _terms("aud") + _terms("act"))
def test_every_positive_term_alone_hits(group: str, term: str) -> None:
    assert match(term, None).band != "none", (group, term)


@pytest.mark.parametrize(("group", "term"), _terms("neg"))
def test_every_neg_term_alone_is_none_and_reported(group: str, term: str) -> None:
    r = match(term, None)
    assert r.band == "none", (group, term)
    assert r.count("neg") >= 1
