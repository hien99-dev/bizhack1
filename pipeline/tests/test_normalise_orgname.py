from __future__ import annotations

import pytest

from bizhack.normalise.orgname import org_name_key


@pytest.mark.parametrize(
    "name",
    [
        "OŠ Vuk Karadžić",
        "ОШ „Вук Караџић“",
        'Osnovna škola "Vuk Karadžić"',
        "Основна школа «Вук Караџић»",
        "JU OŠ 'Vuk Karadžić'",
        "Javna ustanova Osnovna škola Vuk Karadžić",
        "O.Š. Vuk Karadžić",
    ],
)
def test_school_variants_share_key(name: str) -> None:
    assert org_name_key(name, "RS").key == "os vuk karadzic"


@pytest.mark.parametrize(
    ("name", "country", "key", "forms"),
    [
        ("Mercator d.o.o.", "SI", "mercator", ("doo",)),
        ("MERCATOR D.O.O", "SI", "mercator", ("doo",)),
        ("Igraonica Zvrk j.d.o.o.", "HR", "igraonica zvrk", ("jdoo",)),
        ("Hoteli Maestral d.d.", "HR", "hoteli maestral", ("dd",)),
        ("Telekom Srbija a.d.", "RS", "telekom srbija", ("ad",)),
        ("ПРИМЕР ДОО", "RS", "primer", ("doo",)),
        ("АД Пример", "MK", "ad primer", ()),  # company forms are stripped only at the end
        ("Пример ДООЕЛ Скопје", "MK", "primer dooel skopje", ()),
        ("Пример ДООЕЛ", "MK", "primer", ("dooel",)),
        ("Frizerski obrt Ana", "HR", "frizerski obrt ana", ()),
        ("Obrt Ana", "HR", "ana", ("obrt",)),
        ("Janez Novak s.p.", "SI", "janez novak", ("sp",)),
        ("JP Pošta Srbije", "RS", "posta srbije", ("jp",)),
        ("ЈП Пошта Србије", "RS", "posta srbije", ("jp",)),
        ("ЈУ Народна библиотека", "RS", "narodna biblioteka", ("ju",)),
        ("JKP Vodovod", "RS", "vodovod", ("jkp",)),
        ("Javno komunalno preduzeće Vodovod", "RS", "vodovod", ("jkp",)),
        ("PU Radosno detinjstvo", "RS", "radosno detinjstvo", ("pu",)),
        ("Predškolska ustanova Radosno detinjstvo", "RS", "radosno detinjstvo", ("pu",)),
        ("Udruga roditelja Korak po korak", "HR", "roditelja korak po korak", ("udruga",)),
        ("Udruženje građana Zvezdice", "RS", "zvezdice", ("ug",)),
        ("UG Zvezdice", "BA", "zvezdice", ("ug",)),
        ("Ustanova kulture Vuk", "RS", "kulture vuk", ("ustanova",)),
        ("Alba sh.p.k.", "AL", "alba", ("shpk",)),
        ("Alba SH.A.", "AL", "alba", ("sha",)),
        ("Kosova Kids L.L.C.", "XK", "kosova kids", ("llc",)),
        ("OJQ Fëmijët e Kosovës", "XK", "femijet e kosoves", ("ojq",)),
        ("Fondacioni Ylberi OJF", "AL", "fondacioni ylberi", ("ojf",)),
    ],
)
def test_legal_forms_stripped(name: str, country: str, key: str, forms: tuple[str, ...]) -> None:
    result = org_name_key(name, country)
    assert result.key == key
    assert result.legal_forms == forms


def test_institution_abbreviations() -> None:
    assert org_name_key("Srednja škola Bedekovčina", "HR").key == "ss bedekovcina"
    assert org_name_key("SŠ Bedekovčina", "HR").key == "ss bedekovcina"
    assert org_name_key("Dječji vrtić Maslačak", "HR").key == org_name_key("DV Maslačak", "HR").key
    assert org_name_key("Osnovna šola Prule", "SI").key == "os prule"
    assert org_name_key("ООУ „Гоце Делчев“", "MK").key == "oou goce delcev"
    assert org_name_key("Dom kulture Čačak", "RS").key == "dom kulture cacak"  # stays


def test_never_stripped_to_empty() -> None:
    assert org_name_key("Udruga", "HR").key == "udruga"
    assert org_name_key("d.o.o.", "HR").key == "d o o"
    assert org_name_key("", "HR").key == ""


def test_acronyms() -> None:
    assert org_name_key("Muzej suvremene umjetnosti", "HR").acronyms == ("msu",)
    czk = org_name_key("Centar za kulturu Vršac", "RS")
    assert czk.acronyms == ("ckv", "czkv")
    assert czk.acronym == "ckv"
    assert org_name_key("SKC d.o.o.", "RS").acronyms == ()  # single token: compare key instead
    assert org_name_key("SKC d.o.o.", "RS").acronym == ""


def test_dj_mode_and_country_optional() -> None:
    assert org_name_key("Udruženje građana Đurđevak").key == "djurdjevak"
    assert org_name_key("Udruženje građana Đurđevak", dj_mode="d").key == "durdevak"
