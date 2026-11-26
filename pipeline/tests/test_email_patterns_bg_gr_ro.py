"""BG/GR/RO local-part variants: Streamlined + legacy BG, ELOT + Greeklish GR, folded RO, aliases."""

from __future__ import annotations

import pytest

from bizhack.email import (
    candidates,
    detect_name_lang,
    given_name_aliases,
    infer_pattern,
    local_part_variants,
    match_pairs,
    name_variants,
)
from bizhack.normalise import bg_variants, greeklish_variants, to_latin

# --- Bulgarian -------------------------------------------------------------------------------------


def test_bg_surname_spellings():
    lasts = [ln for _, ln in name_variants("Борислав", "Стойчев", "bg")]
    assert lasts[0] == "stoychev"  # Streamlined 2009 first
    assert {"stoychev", "stoichev", "stojchev"} <= set(lasts)
    assert [ln for _, ln in name_variants("", "Христов", "bg")] == ["hristov", "khristov"]


def test_bg_variants_come_from_the_normalise_helpers():
    pairs = name_variants("", "Стойчев", "bg")
    assert [ln for _, ln in pairs] == bg_variants("Стойчев")
    assert name_variants("Борислав", "", "bg")[0] == (to_latin("Борислав", "bg").lower(), "")


def test_bg_axes_switch_together_for_both_names():
    pairs = name_variants("Христо", "Христов", "bg")
    assert pairs == [("hristo", "hristov"), ("khristo", "khristov")]
    assert ("hristo", "khristov") not in pairs


def test_bg_streamlined_rules_in_local_parts():
    assert name_variants("Цветан", "Щерев", "bg")[0] == ("tsvetan", "shterev")
    assert name_variants("Мария", "Иванова", "bg")[0] == ("maria", "ivanova")  # final -ия -> -ia
    firsts = {f for f, _ in name_variants("Надежда", "Иванова", "bg")}
    assert {"nadezhda", "nadejda", "nadezda"} <= firsts
    assert {f for f, _ in name_variants("Мария", "Иванова", "bg")} >= {"maria", "mariya", "marija"}


def test_bg_detection_without_lang():
    # Й/Я/Ю/Ь/Ъ/Щ are not Serbian/Macedonian letters, so these names get the Bulgarian spellings.
    assert name_variants("Борислав", "Стойчев")[0] == ("borislav", "stoychev")
    assert name_variants("Мария", "Иванова")[0] == ("maria", "ivanova")
    assert detect_name_lang("Борислав Стойчев") == "bg"
    assert detect_name_lang("Ъгъл Щерев") == "bg"
    assert detect_name_lang("Ђорђе Ђурић") is None
    assert detect_name_lang("Ѓорѓи Цветковски") is None
    assert detect_name_lang("Ivana Horvat") is None
    # no Bulgarian-only letter: the sr/me/mk union keeps applying unless lang='bg' is passed
    assert name_variants("Петър", "Петров")[0] == ("petar", "petrov")
    assert name_variants("Цветан", "Петров")[0] == ("cvetan", "petrov")
    assert name_variants("Цветан", "Петров", "bg")[0] == ("tsvetan", "petrov")


def test_bg_compound_given_name():
    pairs = name_variants("Ана-Мария", "Стойчева", "bg")
    assert pairs[:4] == [
        ("anamaria", "stoycheva"),
        ("ana", "stoycheva"),
        ("ana-maria", "stoycheva"),
        ("ana.maria", "stoycheva"),
    ]


def test_bg_candidates_and_local_parts():
    assert candidates("Борислав", "Стойчев", "muzei-plovdiv.bg", lang="bg") == [
        "borislav.stoychev@muzei-plovdiv.bg",
        "borislav.stoichev@muzei-plovdiv.bg",
        "borislavstoychev@muzei-plovdiv.bg",
        "borislav.stojchev@muzei-plovdiv.bg",
    ]
    locals_ = local_part_variants("Борислав", "Стойчев", "bg")
    assert {"b.stoychev", "bstoychev", "stoychev.borislav", "b.stoichev"} <= set(locals_)
    assert all(lp.isascii() for lp in locals_)
    assert candidates("Борислав", "Стойчев", "abv.bg", lang="bg") == []  # free-mail: never guessed


# --- Greek -----------------------------------------------------------------------------------------


def test_gr_elot_first_then_greeklish():
    pairs = name_variants("Γιώργος", "Παπαδόπουλος")
    assert pairs[0] == ("giorgos", "papadopoulos")  # ELOT 743
    lasts = {ln for _, ln in pairs}
    assert {"papadopoulos", "papadopulos"} <= lasts
    assert "giwrgos" in {f for f, _ in pairs}
    assert [ln for _, ln in name_variants("", "Παπαδόπουλος")] == greeklish_variants("Παπαδόπουλος")


def test_gr_female_surname_is_the_persons_own_form():
    lasts = {ln for _, ln in name_variants("Μαρία", "Παπαδοπούλου")}
    assert {"papadopoulou", "papadopulu"} <= lasts
    assert "papadopoulos" not in lasts  # candidates never switch the person's gender form
    assert all("papadopoulos" not in c for c in candidates("Μαρία", "Παπαδοπούλου", "hotel.gr", max_n=50))


def test_gr_gender_forms_widen_matching_only():
    wide = {ln for _, ln in name_variants("Μαρία", "Παπαδοπούλου", gender_forms=True)}
    assert {"papadopoulou", "papadopoulos", "papadopulos"} <= wide
    assert {"papadopoulou", "papadopoulos"} <= {ln for _, ln in match_pairs("Μαρία", "Παπαδοπούλου")}
    # invariant genitive surnames and non-Greek names have no other form
    invariant = {ln for _, ln in name_variants("Νίκος", "Γεωργίου", gender_forms=True)}
    assert invariant == set(greeklish_variants("Γεωργίου"))
    assert name_variants("Ivana", "Horvat", gender_forms=True) == [("ivana", "horvat")]
    # Latin-script Greek names with lang='el'
    assert ("maria", "papadopoulos") in name_variants("Maria", "Papadopoulou", "el", gender_forms=True)


def test_gr_all_caps_register_names():
    assert name_variants("ΓΕΩΡΓΙΟΣ", "ΠΑΠΑΔΟΠΟΥΛΟΣ")[0] == ("georgios", "papadopoulos")
    firsts = [f for f, _ in name_variants("ΠΑΝΑΓΙΩΤΗΣ-ΠΑΡΗΣ", "ΠΑΠΑΔΟΠΟΥΛΟΣ")]
    assert firsts[:4] == ["panagiotisparis", "panagiotis", "panagiotis-paris", "panagiotis.paris"]


def test_gr_digit_greeklish_is_not_a_local_part():
    firsts = {f for f, _ in name_variants("Θεόδωρος", "Παπάς")}
    assert "theodoros" in firsts
    assert not any(ch.isdigit() for f in firsts for ch in f)  # '8eodoros' chat spelling is dropped


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("Γεώργιος", ["Γιώργος", "Yiorgos", "George"]),
        ("ΓΕΩΡΓΙΟΣ", ["Γιώργος", "Yiorgos", "George"]),
        ("Georgios", ["Γιώργος", "Yiorgos", "George"]),
        ("Γιώργος", ["Γεώργιος"]),
        ("Κωνσταντίνος", ["Κώστας", "Ντίνος"]),
        ("Τάκης", ["Δημήτριος", "Παναγιώτης"]),
        ("Κική", ["Κυριακή", "Αγγελική"]),
        ("Χαράλαμπος", ["Χάρης", "Μπάμπης"]),
        ("Ivana", []),
        ("", []),
    ],
)
def test_given_name_aliases(given, expected):
    assert given_name_aliases(given) == expected


def test_gr_aliases_rank_after_the_own_elot_spelling():
    pairs = name_variants("Γεώργιος", "Παπαδόπουλος")
    assert pairs[:2] == [("georgios", "papadopoulos"), ("giorgos", "papadopoulos")]
    assert name_variants("Γεώργιος", "Παπαδόπουλος", aliases=False)[0:2] == [
        ("georgios", "papadopoulos"),
        ("gewrgios", "papadopoulos"),
    ]
    assert candidates("Γεώργιος", "Παπαδόπουλος", "hotel.gr", max_n=2) == [
        "georgios.papadopoulos@hotel.gr",
        "giorgos.papadopoulos@hotel.gr",
    ]
    # aliases need a Greek context: a Croatian 'Maria' gets no Greek nicknames
    assert name_variants("Maria", "Horvat") == [("maria", "horvat")]
    assert ("mairi", "papadopoulou") in name_variants("Maria", "Papadopoulou", "el")


def test_gr_known_pattern_with_alias():
    got = candidates("Γεώργιος", "Παπαδόπουλος", "hotel.gr", pattern="f.last", max_n=3)
    assert got[0] == "g.papadopoulos@hotel.gr"
    assert "g.papadopulos@hotel.gr" in candidates("Γεώργιος", "Παπαδόπουλος", "hotel.gr", pattern="f.last")


# --- Romanian ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("surname", ["Ștefănescu", "Ştefănescu", "ȘTEFĂNESCU", "Ştefănescu"])
def test_ro_diacritics_fold(surname):
    assert name_variants("Ion", surname, "ro") == [("ion", "stefanescu")]
    assert name_variants("Ion", surname) == [("ion", "stefanescu")]


def test_ro_compound_given_names():
    pairs = name_variants("Ana-Maria", "Ștefănescu", "ro")
    assert pairs == [
        ("anamaria", "stefanescu"),
        ("ana", "stefanescu"),
        ("ana-maria", "stefanescu"),
        ("ana.maria", "stefanescu"),
    ]
    locals_ = local_part_variants("Ana-Maria", "Ștefănescu", "ro")
    assert locals_[0] == "anamaria.stefanescu"
    assert {"ana-maria.stefanescu", "ana.maria.stefanescu", "stefanescu.anamaria", "a.stefanescu"} <= set(
        locals_
    )
    assert ("anamaria", "popescu") in name_variants("Ana Maria", "Popescu", "ro")  # spaced double name


def test_ro_hungarian_minority_names_fold():
    assert name_variants("István", "Kovács", "ro") == [("istvan", "kovacs")]
    assert name_variants("Ţăranu", "Ileana") == [("taranu", "ileana")]


def test_hyphenated_given_names_other_packs_keep_old_forms_first():
    pairs = name_variants("Ana-Marija", "Horvat")
    assert pairs[:2] == [("anamarija", "horvat"), ("ana", "horvat")]
    assert {("ana-marija", "horvat"), ("ana.marija", "horvat")} <= set(pairs)


# --- pattern inference ----------------------------------------------------------------------------


def test_infer_pattern_bg_with_patronymic_and_legacy_spellings():
    observed = [
        ("Борислав Христов Стойчев", "b.stoychev@muzei-plovdiv.bg"),  # patronymic dropped
        ("Надежда Петрова", "n.petrova@muzei-plovdiv.bg"),
        ("Йордан Йорданов", "i.iordanov@muzei-plovdiv.bg"),  # legacy й -> i
    ]
    assert infer_pattern(observed, domain="muzei-plovdiv.bg", lang="bg") == ("f.last", 3)
    assert infer_pattern(observed, domain="muzei-plovdiv.bg") == ("f.last", 3)  # й/ъ detection


def test_infer_pattern_gr_register_names_and_everyday_given_names():
    observed = [
        ("ΠΑΠΑΔΟΠΟΥΛΟΣ ΓΕΩΡΓΙΟΣ", "giorgos.papadopoulos@hotel.gr"),  # surname-first register order
        ("ΠΑΠΑΔΟΠΟΥΛΟΥ ΜΑΡΙΑ", "maria.papadopoulou@hotel.gr"),
        ("Κωνσταντίνος Νικολάου", "kostas.nikolaou@hotel.gr"),  # everyday given name
    ]
    assert infer_pattern(observed, domain="hotel.gr", lang="el") == ("first.last", 3)
    assert infer_pattern(observed, domain="hotel.gr") == ("first.last", 3)  # Greek script detected
    assert infer_pattern(observed[2:], domain="hotel.gr") == ("first.last", 1)


def test_infer_pattern_ro_surname_first_register():
    observed = [
        ("POPESCU ION", "ion.popescu@cjmures.ro"),
        ("VIŞOESCU ALEXANDRU - BOGDAN", "alexandru-bogdan.visoescu@cjmures.ro"),
        ("Ana-Maria Ștefănescu", "ana.maria.stefanescu@cjmures.ro"),
    ]
    assert infer_pattern(observed, domain="cjmures.ro", lang="ro") == ("first.last", 3)
