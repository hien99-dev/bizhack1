"""BG / GR / RO (+ hu, ru, Greeklish, Latin Bulgarian) condition lexicon: required bands, the native-review
NEG examples, weak_only universal programmes, inflected phrases and group wiring."""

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
from bizhack.lexicon.model import Condition, condition_term_keys, parse_term

COND_PATH = default_lexicon_dir() / "conditions" / "kids_family_events.yaml"
NEW_GROUPS = ("bg", "bg_latn", "ru", "el", "el_greeklish", "ro", "hu")


@cache
def _condition() -> Condition:
    return load_condition(COND_PATH)


@cache
def _matcher(country: str) -> ConditionMatcher:
    return ConditionMatcher(compile_condition(_condition(), country=country))


def match(text: str, country: str) -> MatchResult:
    r = _matcher(country).match(text)
    for h in r.hits:  # offsets always map back to the original text
        assert h.text == text[h.start : h.end]
    return r


def kinds(r: MatchResult) -> set[str]:
    return {h.kind for h in r.hits}


# --------------------------------------------------------------------------- required cases


@pytest.mark.parametrize(
    ("country", "text", "band"),
    [
        ("GR", "Εκδηλώσεις για παιδιά και οικογένειες", "strong"),
        ("GR", "Υπουργείο Παιδείας", "none"),
        ("BG", "Работилница за деца в читалището", "strong"),
        ("BG", "семеен хотел", "none"),
        ("RO", "Ateliere pentru copii și familii", "strong"),
        ("RO", "copii legalizate", "none"),
        ("RO", "Școala altfel", "weak"),
        ("GR", "ergastiri gia paidia", "strong"),  # Greeklish caption: STRONG by design
    ],
)
def test_required_cases(country: str, text: str, band: str) -> None:
    assert match(text, country).band == band


def test_greeklish_caption_design() -> None:
    r = match("Το Σάββατο ergastiri gia paidia sto mouseio!!", "GR")
    assert r.band == "strong"
    assert ("strong", "ergastiri gia paidia") in {(h.kind, h.text) for h in r.hits}
    assert match("ergastiria", "GR").band == "weak"  # ACT only
    assert match("gia paidia", "GR").band == "weak"  # AUD only


def test_school_altfel_is_never_strong_alone_or_with_audience() -> None:
    r = match("Școala altfel", "RO")
    assert [h.kind for h in r.hits] == ["weak_only"]
    assert match("Școala altfel cu elevii și copiii", "RO").band == "weak"
    # a real kids programme on the same page is still strong
    assert match("Școala altfel: ateliere pentru copii", "RO").band == "strong"


# --------------------------------------------------------------------------- NEG examples (native review)


@pytest.mark.parametrize(
    "text",
    [
        "семеен хотел",
        "Семейни хотели в Банско",
        "Детски болести и педиатрия",
        "детските болести",
        "Детайли за проекта",
        "Сачмени лагери и уплътнения",
        "профил на купувача",
        "Профил на купувача и обществени поръчки",
        "Игрална зала с игрални автомати",
        "валутен курс на еврото",
        "Конкурс за длъжност директор",
        "Записване в първи клас",
        "Детска млечна кухня",
        "Кръжоци, клубове и школи по изкуства - няма",
        "мебели за детска стая",
        "Детска градина № 5",
    ],
)
def test_bulgarian_neg(text: str) -> None:
    r = match(text, "BG")
    assert r.band == "none", (text, r.hits)
    assert r.count("neg") >= 1


@pytest.mark.parametrize(
    "text",
    [
        "Υπουργείο Παιδείας και Θρησκευμάτων",
        "παιδεία",
        "Παιδίατρος Δρ. Ιωάννου, παιδιατρική κλινική",
        "Οικογενειακή επιχείρηση από το 1960",
        "Οικογενειακή ταβέρνα στο λιμάνι",
        "Οικογενειακός γιατρός",
        "Πιστοποιητικό οικογενειακής κατάστασης",
        "Οικογενειακός προγραμματισμός",
        "Συντήρηση παιδικών χαρών του Δήμου",
        "Εργαστήρια Δεξιοτήτων στο νηπιαγωγείο",
        "Εργαστήριο Πληροφορικής",
        "Ωράριο εορτών του καταστήματος",
        "Χριστουγεννιάτικες προσφορές",
        "Ανοικτός ηλεκτρονικός διαγωνισμός",
        "Κέντρο Ανοιχτής Προστασίας Ηλικιωμένων (ΚΑΠΗ)",
        "Τρίτη ηλικία",
        "Μαθητεία ΔΥΠΑ",
        "Κάμπινγκ στη Χαλκιδική",
    ],
)
def test_greek_neg(text: str) -> None:
    r = match(text, "GR")
    assert r.band == "none", (text, r.hits)


@pytest.mark.parametrize(
    "text",
    [
        "copii xerox după acte",
        "copii legalizate",
        "copii conforme cu originalul",
        "Dosarul de înscriere: copii după actele de identitate",
        "Medic de familie dr. Popescu",
        "medicina de familie",
        "Pensiune familială în Bran",
        "Protecția copilului (DGASPC)",
        "Alocația de stat pentru copii",
        "Indemnizație pentru creșterea copilului",
        "Jocuri de noroc și păcănele",
        "Program de lucru cu publicul: luni-vineri",
        "Grădinița cu program prelungit nr. 5",
        "Concurs pentru ocuparea postului de director",
        "Cerere de înscriere în clasa pregătitoare",
        "Atelier auto și service",
        "Obiect de activitate: comerț",
        "Codul familiei",
        "Cameră family cu pătuț pentru copii",
    ],
)
def test_romanian_neg(text: str) -> None:
    r = match(text, "RO")
    assert r.band == "none", (text, r.hits)


def test_hungarian_neg_and_positive() -> None:
    assert match("Családi ház eladó", "RO").band == "none"
    assert match("családorvos rendelés", "RO").band == "none"
    assert match("Gyerekprogram és családi nap a művelődési házban", "RO").band == "strong"
    assert match("Táncház gyerekeknek", "RO").band == "strong"
    assert match("Gyerekprogram a városban", "RS").band == "strong"  # Vojvodina via RS + hu


# --------------------------------------------------------------------------- positives, inflection, scripts


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("BG", "Летен лагер за деца в Боровец"),
        ("BG", "Куклен театър за малки и големи"),
        ("BG", "Детските театри и спектакли"),
        ("BG", "Работилницата за деца е всяка събота"),
        ("BG", "Детска игрална зала в мола"),  # specific beats the gambling-hall NEG
        ("BG", "Ден на детето в читалището"),
        ("BG", "rabotilnitsa za detsa v chitalishteto"),
        ("BG", "Detski rozhden den v nashiya tsentar"),
        ("BG", "Анимация для детей в отеле"),
        ("GR", "Διοργάνωση παιδικής παράστασης στην πλατεία"),
        ("GR", "Δαπάνες διοργάνωσης παιδικών εκδηλώσεων"),
        ("GR", "Εκπαιδευτικά προγράμματα για σχολεία και οικογένειες"),
        ("GR", "Το KΔΑΠ μας λειτουργεί καθημερινά"),  # Latin K homoglyph
        ("GR", "Χριστουγεννιάτικο χωριό στην πλατεία"),
        ("GR", "Ακαδημίες ποδοσφαίρου για παιδιά 6-12"),
        ("GR", "Φιλαναγνωσία στη Δημοτική Βιβλιοθήκη"),
        ("GR", "paidikes ekdiloseis sto dimarxeio"),
        ("RO", "Locuri de joacă pentru copii"),
        ("RO", "Activităţile pentru copii încep sâmbătă"),  # cedilla ţ
        ("RO", "Teatrul de păpuși pentru copii"),
        ("RO", "Serbarea copiilor de Crăciun"),
        ("RO", "Petreceri pentru copii și zile de naștere"),
        ("RO", "Școală după școală"),
    ],
)
def test_strong_positives(country: str, text: str) -> None:
    assert match(text, country).band == "strong", text


def test_greek_stems_never_hit_paideia() -> None:
    r = match("Παιδεία, παιδείας, παιδαγωγικός σύλλογος", "GR")
    assert not r.positive_hits
    keys = [t.key for t in compile_condition(_condition(), country="GR").terms if t.kind != "neg"]
    assert "παιδ" not in keys and not any("παιδεια".startswith(k.split(" ")[0].rstrip("*")) for k in keys)
    assert "paideia" not in keys and not any("paideia".startswith(k.split(" ")[0].rstrip("*")) for k in keys)
    assert match("Ακαδημίας 50, Αθήνα", "GR").band == "none"  # street, not a sports academy


def test_greek_weak_only_facilities() -> None:
    assert match("παιδική γωνιά στο εστιατόριο", "GR").band == "weak"
    assert match("Οικογενειακό ξενοδοχείο στη Χαλκιδική", "GR").band == "weak"
    assert match("Νύχτα των Μουσείων", "GR").band == "weak"


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("RO", "Săptămâna verde"),
        ("RO", "Noaptea Muzeelor 2026"),
        ("RO", "Ziua Educației"),
        ("RO", "Serbarea de sfârșit de an școlar"),
        ("RO", "elevii clasei a IV-a"),
        ("BG", "Нощ на музеите"),
        ("BG", "Детска площадка в парка"),
    ],
)
def test_universal_programmes_are_weak_only(country: str, text: str) -> None:
    r = match(text, country)
    assert r.band == "weak"
    assert "weak_only" in kinds(r)
    assert not r.aud_act_pairs


def test_weak_only_does_not_pair_but_real_signals_still_do() -> None:
    # 'Noaptea Muzeelor' next to an audience term stays weak (no ACT survives inside the phrase)
    assert match("Noaptea Muzeelor pentru copii", "RO").band == "weak"
    # a genuine activity phrase nearby makes it strong
    assert match("Noaptea Muzeelor: ateliere pentru copii și părinți", "RO").band == "strong"


def test_bulgarian_lager_camp_vs_bearings() -> None:
    assert match("Летен лагер", "BG").band == "strong"
    assert match("Сачмени лагери SKF", "BG").band == "none"
    assert match("Бира лагер", "BG").band == "none"


def test_romanian_copy_vs_children() -> None:
    assert match("copiile legalizate ale actelor", "RO").band == "none"
    assert match("Copiii au participat la atelier", "RO").band == "strong"
    assert match("familiarizarea elevilor cu", "RO").band == "weak"  # weak_only 'elevilor' only


# --------------------------------------------------------------------------- wiring


def test_new_groups_exist_with_all_roles() -> None:
    cond = _condition()
    for g in NEW_GROUPS:
        grp = cond.groups[g]
        assert grp.aud and grp.act and grp.strong and grp.neg, g
    for g in ("bg", "el", "ro"):
        assert cond.groups[g].weak_only, g
    assert cond.version >= 2


def test_rs_is_bcms_plus_hu() -> None:
    def terms(country: str | None = None, groups: list[str] | None = None) -> set[tuple[str, str]]:
        cc = compile_condition(_condition(), country=country, groups=groups)
        return {(t.kind, t.key) for t in cc.terms}

    assert terms("RS") == terms("HR") | terms(groups=["hu"])


@pytest.mark.parametrize("group", NEW_GROUPS)
def test_every_weak_only_term_alone_is_weak(group: str) -> None:
    for raw in _condition().groups[group].weak_only:
        text, _ = parse_term(raw)
        assert ConditionMatcher(compile_condition(_condition(), groups=[group])).match(text).band == "weak", (
            raw
        )


def test_stem_pattern_keys_compile_with_markers() -> None:
    assert condition_term_keys("activitat* pentru copii") == ["activitat* pentru copii"]
    assert condition_term_keys("παιδικ* παραστασ") == ["παιδικ* παραστασ"]
    cc = compile_condition(_condition(), country="RO")
    assert any(t.key == "loc* de joac" and t.kind == "act" for t in cc.terms)
