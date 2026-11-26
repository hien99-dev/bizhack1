"""Local-part fold variants, pattern rendering, domain pattern inference and candidate ranking."""

from __future__ import annotations

import pytest

from bizhack.email.patterns import (
    PATTERNS,
    can_derive,
    candidates,
    infer_pattern,
    local_part_variants,
    name_variants,
    render,
)


def test_patterns_list():
    assert PATTERNS == (
        "first.last", "firstlast", "f.last", "flast", "first", "last", "first_last", "last.first", "lastf",
        "first-last",
    )  # fmt: skip


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("first.last", "ivana.horvat"),
        ("firstlast", "ivanahorvat"),
        ("f.last", "i.horvat"),
        ("flast", "ihorvat"),
        ("first", "ivana"),
        ("last", "horvat"),
        ("first_last", "ivana_horvat"),
        ("last.first", "horvat.ivana"),
        ("lastf", "horvati"),
        ("first-last", "ivana-horvat"),
    ],
)
def test_render(pattern, expected):
    assert render(pattern, "ivana", "horvat") == expected


def test_render_missing_part():
    assert render("first.last", "ivana", "") is None
    assert render("first", "ivana", "") == "ivana"
    assert render("last", "", "horvat") == "horvat"


def test_dj_variants():
    variants = local_part_variants("Đorđe", "Đurić")
    assert {"djordje.djuric", "dorde.duric"} <= set(variants)
    assert variants[:2] == ["djordje.djuric", "dorde.duric"]
    assert "djordje.duric" not in variants  # spelling axes switch together for both names
    assert local_part_variants("Ђорђе", "Ђурић")[:2] == ["djordje.djuric", "dorde.duric"]


def test_macedonian_variants():
    pairs = name_variants("Ѓорѓи", "Цветковски")
    firsts, lasts = {f for f, _ in pairs}, {lv for _, lv in pairs}
    assert "gjorgji" in firsts
    assert {"cvetkovski", "tsvetkovski"} <= lasts
    variants = local_part_variants("Ѓорѓи", "Цветковски")
    assert variants[0] == "gjorgji.cvetkovski"
    assert {"gjorgji.tsvetkovski", "gorgi.cvetkovski"} <= set(variants)


def test_macedonian_digraph_axes():
    assert name_variants("Жарко", "Шешевски", "mk")[:2] == [("zarko", "sesevski"), ("zarko", "sheshevski")]
    lasts = {lv for _, lv in name_variants("Kiril", "Čačevski", "mk")}
    assert lasts == {"cacevski", "chachevski"}  # č -> c|ch; only ц gets the 'ts' spelling
    assert {lv for _, lv in name_variants("Kiril", "Цацевски", "mk")} == {"cacevski", "tsatsevski"}
    assert {f for f, _ in name_variants("Ќирил", "Х", "mk")} >= {"kjiril", "kiril"}


def test_bcms_names_do_not_get_macedonian_axes():
    pairs = name_variants("Željko", "Šarić")
    assert pairs == [("zeljko", "saric")]
    assert name_variants("Ivan", "Cvitković") == [("ivan", "cvitkovic")]


def test_compound_surnames():
    pairs = name_variants("Ana", "Horvat-Novak")
    lasts = [lv for _, lv in pairs]
    assert lasts[:2] == ["horvatnovak", "horvat"]
    assert {"novak", "horvat-novak"} <= set(lasts)
    spaced = {lv for _, lv in name_variants("Ivana", "Horvat Novak")}
    assert {"horvatnovak", "horvat", "novak"} <= spaced
    assert ("anamarija", "horvat") in name_variants("Ana-Marija", "Horvat")


def test_infer_pattern_from_two_observed():
    observed = [("Ivana Horvat", "ivana.horvat@muzej.hr"), ("Marko Marković", "marko.markovic@muzej.hr")]
    assert infer_pattern(observed) == ("first.last", 2)


def test_infer_pattern_majority_and_fold_variants():
    observed = [
        ("Đorđe Đurić", "dduric@skola.rs"),
        ("Petar Petrović", "ppetrovic@skola.rs"),
        ("Ana Kovač", "ana.kovac@skola.rs"),
        ("Jelena Jovanović", "jjovanovic2@skola.rs"),  # trailing digits ignored
    ]
    assert infer_pattern(observed) == ("flast", 3)


def test_infer_pattern_filters_and_edge_cases():
    observed = [
        ("Ivana Horvat", "ihorvat@muzej.hr"),
        ("Marko Marković", "marko.markovic@drugi.hr"),
        ("Ana", "ana@muzej.hr"),  # no surname: skipped
        ("Petar Perić", "info@muzej.hr"),  # no pattern match
        ("Iva Kos", "not-an-email"),
    ]
    assert infer_pattern(observed, domain="muzej.hr") == ("flast", 1)
    assert infer_pattern(observed, domain="muzej.hr", min_support=2) is None
    assert infer_pattern([("Petar Perić", "info@muzej.hr")]) is None
    assert infer_pattern([]) is None


def test_candidates_unknown_pattern():
    assert candidates("Ivana", "Horvat", "muzej.hr") == [
        "ivana.horvat@muzej.hr",
        "ivanahorvat@muzej.hr",
        "i.horvat@muzej.hr",
        "ihorvat@muzej.hr",
    ]
    assert candidates("Đorđe", "Đurić", "skola.rs", max_n=2) == [
        "djordje.djuric@skola.rs",
        "dorde.duric@skola.rs",
    ]


def test_candidates_known_pattern_first():
    got = candidates("Đorđe", "Đurić", "skola.rs", pattern="flast")
    assert got[:2] == ["ddjuric@skola.rs", "dduric@skola.rs"]
    assert len(got) == 4
    assert candidates("Ivana", "Horvat", "muzej.hr", pattern="last.first", max_n=1) == [
        "horvat.ivana@muzej.hr"
    ]


def test_candidates_idn_and_guards():
    assert candidates("Ivana", "Horvat", "škola.hr", max_n=1) == ["ivana.horvat@xn--kola-f6a.hr"]
    assert candidates("Ivana", "Horvat", "gmail.com") == []
    assert candidates("Ivana", "Horvat", "os-test.skole.hr") == []
    assert candidates("Ivana", "Horvat", "skole.hr") == []
    assert candidates("Ivana", "Horvat", "not a domain") == []
    assert can_derive("muzej.hr") and not can_derive("t-com.hr")
    with pytest.raises(ValueError):
        candidates("Ivana", "Horvat", "muzej.hr", pattern="nope")
