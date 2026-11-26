"""Loaders, validation and compile step for condition / paths / personas / ICP seed data."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from bizhack.lexicon import (
    Condition,
    PersonaPack,
    compile_condition,
    default_lexicon_dir,
    load_condition,
    load_icp_map,
    load_paths,
    load_personas,
)

LEX = default_lexicon_dir()


def _cond(groups: dict, **extra: object) -> Condition:
    return Condition.model_validate({"key": "t", "version": 1, "description": "d", "groups": groups, **extra})


# --------------------------------------------------------------------------- condition


def test_seed_condition_loads_with_expected_groups() -> None:
    cond = load_condition(LEX / "conditions" / "kids_family_events.yaml")
    assert cond.key == "kids_family_events" and cond.version >= 1 and cond.description
    assert cond.window_tokens == 25
    expected = {"sr_latn", "sr_cyrl", "ijekavian_cyrl", "hr", "bs_cnr", "ascii_variants", "sl", "mk", "sq"}
    assert expected <= set(cond.groups)
    negs = {t for g in cond.groups.values() for t in g.neg}
    for required in ("autokamp", "kamping", "OPG", "obiteljsko gospodarstvo", "dečji meni", "dječji meni",
                     "dječji doplatak", "dečiji dodatak", "kinderteller"):  # fmt: skip
        assert required in negs


def test_compile_normalises_both_dj_modes_and_dedupes() -> None:
    cc = compile_condition(
        _cond({"a": {"act": ["rođendan", "rodjendan", "рођендан"], "strong": ["za decu"]}})
    )
    keys = sorted(t.key for t in cc.terms if t.kind == "act")
    assert keys == ["rodendan", "rodjendan"]  # Latin, ASCII and Cyrillic collapse to two keys
    assert len(cc.terms) == 3


def test_cyrillic_and_latin_terms_share_one_key() -> None:
    cc = compile_condition(
        _cond({"lat": {"strong": ["radionice za decu"]}, "cyr": {"strong": ["радионице за децу"]}})
    )
    assert [(t.key, t.group) for t in cc.terms] == [("radionice za decu", "lat")]


def test_whole_word_marker_wins_and_short_keys_are_whole_word() -> None:
    cc = compile_condition(_cond({"a": {"aud": ["deca"]}, "b": {"aud": ["deca$"], "neg": ["OPG"]}}))
    by_key = {t.key: t for t in cc.terms}
    assert by_key["deca"].whole_word is True
    assert by_key["opg"].whole_word is True


def test_fingerprint_is_stable_and_group_sensitive() -> None:
    cond = load_condition(LEX / "conditions" / "kids_family_events.yaml")
    assert compile_condition(cond).fingerprint == compile_condition(cond).fingerprint
    assert (
        compile_condition(cond, country="RS").fingerprint != compile_condition(cond, country="SI").fingerprint
    )


def test_compile_country_and_group_errors() -> None:
    cond = load_condition(LEX / "conditions" / "kids_family_events.yaml")
    assert compile_condition(cond, country="rs").groups == tuple(cond.country_groups["RS"])
    with pytest.raises(ValueError, match="no groups for country"):
        compile_condition(cond, country="FR")
    with pytest.raises(ValueError, match="unknown term groups"):
        compile_condition(cond, groups=["nope"])


@pytest.mark.parametrize(
    ("groups", "extra", "msg"),
    [
        ({"a": {"aud": ["de$ca"]}}, {}, "only allowed at the end"),
        ({"a": {"aud": ["!!"]}}, {}, "no letters or digits"),
        ({"a": {"aud": ["deca"], "bogus": ["x"]}}, {}, "Extra inputs"),
        ({"a": {"aud": ["deca"]}}, {"country_groups": {"RS": ["a", "zz"]}}, "unknown groups"),
        ({}, {}, "at least one term group"),
    ],
)
def test_condition_validation(groups: dict, extra: dict, msg: str) -> None:
    with pytest.raises(ValidationError, match=msg):
        _cond(groups, **extra)


def test_load_rejects_non_mapping(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping"):
        load_condition(p)


# --------------------------------------------------------------------------- paths


def test_paths_load_and_match_decoded_cyrillic() -> None:
    paths = load_paths(LEX / "paths.yaml")
    assert {"events", "kids", "contact", "people", "about", "low_value"} <= set(paths.categories)
    assert paths.categories["low_value"].weight < 0 < paths.categories["events"].weight
    assert paths.categories_in("/настани/детски") == {"events"}
    assert paths.categories_in("/radionice-za-decu/") == {"events", "kids"}
    assert paths.categories_in("/onama") == {"about"}
    assert paths.categories_in("/timetable") == set()  # 'tim' is whole-word only
    assert paths.categories_in("Događanja") == {"events"}


# --------------------------------------------------------------------------- personas


@pytest.fixture(scope="module")
def personas() -> PersonaPack:
    return load_personas(LEX / "personas.yaml")


@pytest.mark.parametrize(
    ("country", "role", "persona", "tier"),
    [
        ("RS", "Direktorka Narodne biblioteke", "head", "T1"),
        ("RS", "директор", "head", "T1"),
        ("RS", "в.д. директора", "head", "T1"),
        ("RS", "Zamenik direktora", "deputy_head", "T2"),
        ("RS", "Upravnik tržnog centra", "mall_manager", "T2"),
        ("RS", "Urednica dečjeg programa", "program_events", "T2"),
        ("RS", "уредник дечјег програма", "program_events", "T2"),
        ("RS", "Menadžer marketinga i PR", "marketing_pr", "T2"),
        ("RS", "Kustos-pedagog", "museum_educator", "T2"),
        ("RS", "bibliotekarka dečjeg odeljenja", "children_librarian", "T2"),
        ("RS", "Bibliotekar", "staff", "T3"),
        ("RS", "Menadžer igraonice", "playroom_manager", "T2"),
        ("HR", "Ravnateljica", "head", "T1"),
        ("HR", "v.d. ravnatelja", "head", "T1"),
        ("HR", "Voditeljica dječjeg odjela", "children_librarian", "T2"),
        ("HR", "Dječja knjižničarka", "children_librarian", "T2"),
        ("HR", "Muzejska pedagoginja", "museum_educator", "T2"),
        ("HR", "Školski pedagog", "school_pedagogue", "T2"),
        ("HR", "odnosi s javnošću", "marketing_pr", "T2"),
        ("HR", "Predsjednica udruge", "association_head", "T1"),
        ("HR", "Tajnik", "secretary", "T1"),
        ("ME", "Direktorica", "head", "T1"),
        ("ME", "Предсједник", "association_head", "T1"),
        ("ME", "Koordinatorka programa", "program_events", "T2"),
    ],
)
def test_persona_titles(personas: PersonaPack, country: str, role: str, persona: str, tier: str) -> None:
    m = personas.match_title(country, role)
    assert m is not None, role
    assert (m.persona_key, m.tier) == (persona, tier)


def test_persona_excluded_unknown_and_errors(personas: PersonaPack) -> None:
    assert personas.match_title("RS", "Animatorka") is None
    assert personas.match_title("RS", "Animator i koordinator programa").persona_key == "program_events"
    assert personas.match_title("HR", "Domar") is None
    with pytest.raises(ValueError, match="no personas"):
        personas.match_title("FR", "directeur")


def test_persona_title_owned_by_one_persona() -> None:
    data = {
        "version": 1,
        "countries": {"rs": {"personas": {
            "a": {"tier": "T1", "titles": ["direktor"]},
            "b": {"tier": "T2", "titles": ["директор"]},
        }}},
    }  # fmt: skip
    with pytest.raises(ValidationError, match="maps to both"):
        PersonaPack.model_validate(data)


# --------------------------------------------------------------------------- ICP map


def test_icp_map_starter_codes() -> None:
    icp = load_icp_map(LEX / "icp_nace.yaml")
    codes = {c for e in icp.icps.values() for c in e.nace}
    for code in ("85.10", "85.20", "85.31", "91.01", "91.02", "90.04", "93.11", "93.12", "93.21", "93.29",
                 "55.10", "56.10", "68.20", "84.11", "94.99"):  # fmt: skip
        assert code in codes
    mall = icp.icps["shopping_mall"]
    assert mall.nace == ["68.20"] and mall.nace_too_broad
    assert "shopping_mall" in mall.dataforseo_categories and "shop=mall" in mall.osm_tags
    assert "too broad" in mall.notes
    assert mall.matches_name("ТЦ Ушће") and mall.matches_name("Tržni centar Big")
    assert not mall.matches_name("Tcentar d.o.o.")
    assert sum(e.nace_too_broad for e in icp.icps.values()) == 1


def test_icp_validation() -> None:
    from bizhack.lexicon import IcpEntry

    with pytest.raises(ValidationError, match="NACE"):
        IcpEntry.model_validate({"label": "x", "icp_class": "public", "nace": ["8510"]})
    with pytest.raises(ValidationError, match="OSM"):
        IcpEntry.model_validate(
            {"label": "x", "icp_class": "public", "nace": ["85.10"], "osm_tags": ["kindergarten"]}
        )
