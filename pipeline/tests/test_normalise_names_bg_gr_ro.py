"""Name keys and person-name splitting for Bulgaria, Greece and Romania."""

from __future__ import annotations

import pytest

from bizhack.normalise import greek_surname_forms, name_keys, name_variant_keys, split_person_name


def test_name_keys_bulgarian() -> None:
    assert name_keys("Борислав Стойчев", "bg") == {
        "name_latn": "Borislav Stoychev",
        "key_ascii_dj": "borislav stoychev",
        "key_ascii_d": "borislav stoychev",
        "key_digraph": "borislav stoychev",
    }
    assert name_keys("ЖИВКО ЦВЕТКОВ", "bg")["name_latn"] == "ZHIVKO TSVETKOV"
    assert name_keys("Мария Щерева", None)["name_latn"] == "Maria Shtereva"  # Щ: auto-detected BG


def test_name_keys_greek() -> None:
    keys = name_keys("Γεώργιος Παπαδόπουλος", "el")
    assert keys == {
        "name_latn": "Georgios Papadopoulos",
        "key_ascii_dj": "georgios papadopoulos",
        "key_ascii_d": "georgios papadopoulos",
        "key_digraph": "georgios papadopoulos",
    }
    assert name_keys("Γεώργιος Παπαδόπουλος") == keys  # Greek is detected without lang
    assert name_keys("ΧΡΗΣΤΟΣ ΓΕΩΡΓΙΑΔΗΣ", "el")["key_ascii_dj"] == "christos georgiadis"


def test_name_keys_romanian() -> None:
    cedilla = name_keys("Ştefan Ţurcanu", "ro")
    assert cedilla["name_latn"] == "Ștefan Țurcanu"
    assert cedilla["key_ascii_dj"] == "stefan turcanu"
    assert name_keys("Ștefan Țurcanu", "ro") == cedilla
    assert name_keys("Kovács István", "ro")["key_ascii_d"] == "kovacs istvan"


def test_name_keys_unchanged_for_serbian() -> None:
    assert name_keys("Ђорђе Живковић")["key_digraph"] == "djordje zhivkovic"


def test_name_variant_keys() -> None:
    bg = name_variant_keys("Надежда Цветкова", "bg")
    assert bg[0] == "nadezhda tsvetkova"
    assert {"nadezda cvetkova", "nadejda tsvetkova", "nadezhda cvetkova"} <= set(bg)
    gr = name_variant_keys("Γιώργος Παπαδόπουλος")
    assert gr[0] == "giorgos papadopoulos"
    assert "giorgos papadopulos" in gr and all(k.isascii() for k in gr)
    ro = name_variant_keys("Ion Romîn", "ro")
    assert ro[0] == "ion romin"
    assert name_variant_keys("Ana Horvat") == ["ana horvat"]
    assert len(name_variant_keys("Жечка Щерева-Цонева", "bg", limit=5)) == 5


@pytest.mark.parametrize(
    ("full", "kwargs", "expected"),
    [
        # Romanian registers: 'SURNAME GIVEN-NAMES', spaced hyphen rejoined
        ("VIŞOESCU ALEXANDRU - BOGDAN", {"order": "surname_first"}, ("ALEXANDRU-BOGDAN", "VIŞOESCU")),
        ("POPESCU ION VASILE", {"order": "surname_first"}, ("ION VASILE", "POPESCU")),
        ("POPESCU ION VASILE", {"order": "auto", "lang": "ro"}, ("ION VASILE", "POPESCU")),
        ("prof. POPESCU Ion", {"order": "auto"}, ("Ion", "POPESCU")),
        ("Ion POPESCU", {"order": "auto"}, ("Ion", "POPESCU")),
        ("Ana - Maria Pop", {}, ("Ana-Maria", "Pop")),
        ("Ivan Horvat - ravnatelj", {}, ("Ivan", "Horvat - ravnatelj")),  # lower-case: not a name part
        # Romanian titles
        ("prof. univ. dr. ing. Ion Ionescu", {}, ("Ion", "Ionescu")),
        ("conf. univ. dr. Maria Pop", {}, ("Maria", "Pop")),
        ("ec. Ion Pop", {}, ("Ion", "Pop")),
        ("jr. av. Ana Pop", {}, ("Ana", "Pop")),
        ("arh. Dan Pop", {}, ("Dan", "Pop")),
        ("pr. paroh Ioan Pop", {}, ("Ioan", "Pop")),
        ("muzeograf Ana Pop", {}, ("Ana", "Pop")),
        ("prof. înv. primar Maria Pop", {}, ("Maria", "Pop")),
        ("d-na Maria Pop", {}, ("Maria", "Pop")),
        ("dl Ion Pop", {}, ("Ion", "Pop")),
        ("Ed Sheeran", {}, ("Ed", "Sheeran")),  # 'ed.' is a title only with its dot
        # Greek
        ("ΠΑΠΑΔΟΠΟΥΛΟΣ ΓΕΩΡΓΙΟΣ ΤΟΥ ΙΩΑΝΝΗ", {"order": "surname_first"}, ("ΓΕΩΡΓΙΟΣ", "ΠΑΠΑΔΟΠΟΥΛΟΣ")),
        ("ΠΑΠΑΔΟΠΟΥΛΟΣ ΓΕΩΡΓΙΟΣ του Ιωάννου", {"order": "auto", "lang": "el"}, ("ΓΕΩΡΓΙΟΣ", "ΠΑΠΑΔΟΠΟΥΛΟΣ")),
        ("Γεώργιος Παπαδόπουλος του Ιωάννη", {}, ("Γεώργιος", "Παπαδόπουλος")),
        ("κ. Γιώργος Παπαδόπουλος", {}, ("Γιώργος", "Παπαδόπουλος")),
        ("κα Μαρία Παπαδοπούλου", {}, ("Μαρία", "Παπαδοπούλου")),
        ("Δρ. Νίκος Γεωργίου", {}, ("Νίκος", "Γεωργίου")),
        ("Κ. Παπαδόπουλος", {}, ("Κ.", "Παπαδόπουλος")),  # capital Κ. is an initial, not 'κ.'
        ("ΣΠΥΡΟΣ (ΣΑΚΗΣ) ΠΑΠΑΣ", {}, ("ΣΠΥΡΟΣ", "ΠΑΠΑΣ")),
        # Bulgarian: patronymic dropped, titles
        ("Борислав Христов Стойчев", {"lang": "bg"}, ("Борислав", "Стойчев")),
        ("ВЕСЕЛИН БОЖИДАРОВ ДАНЕВ", {"lang": "bg", "order": "auto"}, ("ВЕСЕЛИН", "ДАНЕВ")),
        ("СТОЙЧЕВ БОРИСЛАВ ХРИСТОВ", {"lang": "bg", "order": "surname_first"}, ("БОРИСЛАВ", "СТОЙЧЕВ")),
        ("Себахтин Али Мехмед", {"lang": "bg"}, ("Себахтин", "Мехмед")),
        ("Татяна Борисова-Динова", {"lang": "bg"}, ("Татяна", "Борисова-Динова")),
        ("проф. д-р инж. Иван Петров", {}, ("Иван", "Петров")),
        ("гл. ас. Мария Иванова", {}, ("Мария", "Иванова")),
        ("ст.н.с. Мария Иванова", {}, ("Мария", "Иванова")),
        ("г-жа Мария Иванова", {}, ("Мария", "Иванова")),
        ("г-н Петър Петров", {}, ("Петър", "Петров")),
        ("Борислав Христов Стойчев", {}, ("Борислав", "Христов Стойчев")),  # default unchanged
    ],
)
def test_split_person_name_bg_gr_ro(full: str, kwargs: dict, expected: tuple[str, str]) -> None:
    assert split_person_name(full, **kwargs) == expected


def test_split_person_name_defaults_unchanged() -> None:
    assert split_person_name("Ana Marija Horvat") == ("Ana", "Marija Horvat")
    assert split_person_name("Horvat, Ivan", order="surname_first") == ("Ivan", "Horvat")
    assert split_person_name("POPESCU ION") == ("POPESCU", "ION")  # given_first unless asked
    assert split_person_name("Madonna", order="surname_first") == ("Madonna", "")


@pytest.mark.parametrize(
    ("given", "male", "female"),
    [
        ("Παπαδόπουλος", "Παπαδόπουλος", "Παπαδοπούλου"),
        ("Παπαδοπούλου", "Παπαδόπουλος", "Παπαδοπούλου"),
        ("Γεωργιάδης", "Γεωργιάδης", "Γεωργιάδου"),
        ("Γεωργιάδου", "Γεωργιάδης", "Γεωργιάδου"),
        ("Παπαδάκης", "Παπαδάκης", "Παπαδάκη"),
        ("Παπαδάκη", "Παπαδάκης", "Παπαδάκη"),
        ("Παππάς", "Παππάς", "Παππά"),
        ("Καραμανλής", "Καραμανλής", "Καραμανλή"),
        ("Γεωργίου", "Γεωργίου", "Γεωργίου"),  # invariant genitive surname
        ("Οικονόμου", "Οικονόμου", "Οικονόμου"),
        ("ΠΑΠΑΔΟΠΟΥΛΟΣ", "ΠΑΠΑΔΟΠΟΥΛΟΣ", "ΠΑΠΑΔΟΠΟΥΛΟΥ"),
        ("ΓΕΩΡΓΙΑΔΟΥ", "ΓΕΩΡΓΙΑΔΗΣ", "ΓΕΩΡΓΙΑΔΟΥ"),
        ("Παπαδοπούλου-Νικολάου", "Παπαδόπουλος-Νικολάου", "Παπαδοπούλου-Νικολάου"),
        ("Papadopoulos", "Papadopoulos", "Papadopoulou"),
        ("Georgiadou", "Georgiadis", "Georgiadou"),
        ("Papadaki", "Papadakis", "Papadaki"),
        ("Georgiou", "Georgiou", "Georgiou"),
        ("", "", ""),
    ],
)
def test_greek_surname_forms(given: str, male: str, female: str) -> None:
    forms = greek_surname_forms(given)
    assert (forms.male, forms.female) == (male, female)
