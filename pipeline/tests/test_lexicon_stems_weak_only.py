"""Matcher extensions for the BG/GR/RO packs: inner-word stems ('*'), the weak_only role, the
'specific beats generic' NEG rule and homoglyph-repaired alignment. Seed groups must be unaffected."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from bizhack.lexicon import (
    KINDS,
    ConditionMatcher,
    MatchResult,
    align_text,
    compile_condition,
    default_lexicon_dir,
    load_condition,
)
from bizhack.lexicon.index import STEM_MARK, TermIndex, split_pattern
from bizhack.lexicon.model import Condition
from bizhack.normalise import normalise_for_match, repair_homoglyphs

SEED_GROUPS = [
    "sr_latn",
    "sr_cyrl",
    "ijekavian_cyrl",
    "hr",
    "bs_cnr",
    "ascii_variants",
    "sl",
    "mk",
    "sq",
    "intl",
]


def _cond(groups: dict, **extra: object) -> Condition:
    return Condition.model_validate({"key": "t", "version": 1, "description": "d", "groups": groups, **extra})


def _m(groups: dict) -> ConditionMatcher:
    return ConditionMatcher(compile_condition(_cond(groups)))


def _hits(r: MatchResult) -> list[tuple[str, str]]:
    return [(h.kind, h.text) for h in r.hits]


# --------------------------------------------------------------------------- TermIndex stem patterns


def test_split_pattern() -> None:
    assert split_pattern("loc* de joac", False) == ("loc", (("de", False), ("joac", True)))
    assert split_pattern("pentru toat* familia", True) == ("pentru toat", (("familia", False),))
    assert split_pattern("a b* c* d", False) == ("a b", (("c", True), ("d", True)))


@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("locuri de joaca", True),
        ("loc de joaca", True),
        ("locul de joaca pentru copii", True),
        ("la locurile de joaca", True),
        ("locuri joaca", False),  # inner exact word missing
        ("locuri dex joaca", False),  # inner word must be exact, not a stem
        ("alocuri de joaca", False),  # word-start boundary on the trigger
        ("locuri de", False),
    ],
)
def test_stem_pattern_matching(text: str, hit: bool) -> None:
    idx = TermIndex([("loc* de joac", "p", False)])
    assert bool(idx.scan(text)) is hit


def test_stem_pattern_offsets_and_whole_word_last() -> None:
    idx = TermIndex([("paidik* parti", "p", True)])
    [h] = idx.scan("ta paidika parti mas")
    assert (h.start, h.key_end, h.end) == (3, 16, 16)
    assert not idx.scan("paidika partizanoi")  # last word whole-word
    free = TermIndex([("paidik* parast", "p", False)])
    [h] = free.scan("paidikis parastasis")
    assert (h.start, h.key_end, h.end) == (0, 15, 19)
    assert len(free) == 1


def test_plain_and_pattern_keys_coexist() -> None:
    idx = TermIndex([("radionic", "plain", False), ("radionic* za decu", "pattern", False)])
    payloads = sorted(h.payload for h in idx.scan("radionice za decu"))
    assert payloads == ["pattern", "plain"]


# --------------------------------------------------------------------------- term validation


@pytest.mark.parametrize(
    ("term", "msg"),
    [
        ("loc de joac*", "last word is already a stem"),
        ("lo*c de joac", "end of a word"),
        ("loc** de joac", "end of a word"),
        ("l* de joac", "at least 3 letters"),
        ("loc* de joa$c", "only allowed at the end"),
    ],
)
def test_stem_marker_validation(term: str, msg: str) -> None:
    with pytest.raises(ValidationError, match=msg):
        _cond({"a": {"act": [term]}})


def test_stem_marker_works_with_whole_word_and_both_dj_modes() -> None:
    cc = compile_condition(_cond({"a": {"strong": ["rođendan* za decu$"]}}))
    assert sorted((t.key, t.whole_word) for t in cc.terms) == [
        ("rodendan* za decu", True),
        ("rodjendan* za decu", True),
    ]
    m = ConditionMatcher(cc)
    assert m.match("Rođendani za decu").band == "strong"
    assert m.match("rodendani za decu").band == "strong"
    assert m.match("Rođendani za decuuu").band == "none"
    assert STEM_MARK == "*"


# --------------------------------------------------------------------------- weak_only


def test_weak_only_kind_and_band() -> None:
    assert "weak_only" in KINDS
    m = _m(
        {
            "ro": {
                "aud": ["copii$"],
                "act": ["atelier", "serbar"],
                "weak_only": ["școala altfel", "serbar* de sfârșit de an"],
            }
        }
    )
    r = m.match("Școala altfel")
    assert (r.band, _hits(r)) == ("weak", [("weak_only", "Școala altfel")])
    assert r.count("weak_only") == 1 and r.positive_hits
    # never pairs: weak_only + AUD stays weak
    assert m.match("Școala altfel cu copii").band == "weak"
    # cancels the ACT it covers, so it cannot pair through it either
    r = m.match("Serbarea de sfârșit de an pentru copii")
    assert r.band == "weak"
    assert ("act", "Serbarea") not in _hits(r)
    # unrelated AUD + ACT on the page still give strong
    assert m.match("Școala altfel: atelier pentru copii").band == "strong"


def test_neg_beats_weak_only() -> None:
    m = _m({"x": {"neg": ["noaptea muzeelor închis"], "weak_only": ["noaptea muzeelor"]}})
    assert m.match("noaptea muzeelor închis").band == "none"
    assert m.match("noaptea muzeelor").band == "weak"


def test_weak_only_demotes_a_strong_term_in_another_group() -> None:
    m = _m({"intl": {"strong": ["kids corner"]}, "el": {"weak_only": ["kids corner"]}})
    assert m.match("kids corner").band == "weak"  # equal spans: the weak_only wins
    m2 = _m({"intl": {"strong": ["kids corner workshop"]}, "el": {"weak_only": ["kids corner"]}})
    assert m2.match("kids corner workshop").band == "strong"  # a longer phrase covers it


# --------------------------------------------------------------------------- specific beats generic


def test_covering_positive_survives_neg_and_drops_it() -> None:
    m = _m({"bg": {"aud": ["детск"], "strong": ["детска игрална зала"], "neg": ["игрална зала"]}})
    r = m.match("Детска игрална зала в мола")
    assert r.band == "strong"
    assert ("strong", "Детска игрална зала") in _hits(r)
    assert r.count("neg") == 0  # the covered NEG did not apply
    r = m.match("Игрална зала")
    assert (r.band, _hits(r)) == ("none", [("neg", "Игрална зала")])


def test_neg_still_cancels_shorter_or_equal_positives() -> None:
    m = _m({"x": {"aud": ["dečji"], "act": ["kamp"], "neg": ["dečji meni", "kamping"]}})
    assert m.match("dečji meni").band == "none"
    assert m.match("kamping").band == "none"
    assert m.match("kamp").band == "weak"


def test_seed_groups_have_no_covering_pairs() -> None:
    """The 'specific beats generic' rule cannot change the seed (RS/HR/BA/ME/MK/SI/AL/XK) groups."""
    cc = compile_condition(load_condition(default_lexicon_dir() / "conditions" / "kids_family_events.yaml"),
                           groups=SEED_GROUPS)  # fmt: skip
    negs = [t for t in cc.terms if t.kind in ("neg", "weak_only")]
    assert not [t for t in cc.terms if t.kind == "weak_only"]
    for p in (t for t in cc.terms if t.kind not in ("neg", "weak_only")):
        for n in negs:
            i = p.key.find(n.key)
            while i != -1:
                end = i + len(n.key)
                at_word = (i == 0 or p.key[i - 1] == " ") and (
                    not n.whole_word or end == len(p.key) or p.key[end] == " "
                )
                assert not (at_word and len(p.key) > len(n.key)), (p.key, n.key)
                i = p.key.find(n.key, i + 1)
    assert not any(STEM_MARK in t.key for t in cc.terms)


# --------------------------------------------------------------------------- homoglyph-repaired alignment


@pytest.mark.parametrize(
    "text", ["Το KΔΑΠ μας", "ΚΔAΠ «Ουράνιο Τόξο»", "παιδiά και Ηotel Ξενία", "Hotel Ξενία"]
)
def test_align_reproduces_the_repaired_match_key(text: str) -> None:
    aligned = align_text(text)
    assert aligned.text == normalise_for_match(text)
    assert len(repair_homoglyphs(text)) == len(text)
    assert len(aligned.starts) == len(aligned.text)


def test_mixed_script_greek_token_matches_and_maps_back() -> None:
    m = _m({"el": {"strong": ["ΚΔΑΠ"]}})
    text = "Το KΔΑΠ μας"  # Latin K
    r = m.match(text)
    assert r.band == "strong"
    [h] = r.hits
    assert text[h.start : h.end] == "KΔΑΠ" == h.text
