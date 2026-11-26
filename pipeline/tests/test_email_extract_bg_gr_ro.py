"""BG/GR/RO obfuscation words in extraction, and linking addresses to BG/GR/RO names."""

from __future__ import annotations

import pytest

from bizhack.email import classify_email, extract_emails, link_email_to_names


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Greek: παπάκι ('duckling') = @, τελεία = .
        ("Email: info [παπάκι] hotel [τελεία] gr", ["info@hotel.gr"]),
        ("info(παπάκι)hotel.gr", ["info@hotel.gr"]),
        ("info {παπακι} hotel {τελεια} gr", ["info@hotel.gr"]),  # without tonos
        ("ΠΛΗΡΟΦΟΡΙΕΣ: info ΠΑΠΑΚΙ gmail ΤΕΛΕΙΑ com", ["info@gmail.com"]),
        ("γράψτε στο info παπάκι gmail τελεία com για κρατήσεις", ["info@gmail.com"]),
        ("info παπάκι gmail.com", ["info@gmail.com"]),
        ("info at hotel τελεία gr", ["info@hotel.gr"]),
        ("kdap.paidi (at) gmail (τελεία) com", ["kdap.paidi@gmail.com"]),
        # Bulgarian: кльомба / клюмба / маймунка / маймунче = @, точка = .
        ("Имейл: chitalishte_razlog (кльомба) abv (точка) bg", ["chitalishte_razlog@abv.bg"]),
        ("ivan маймунка abv точка bg", ["ivan@abv.bg"]),
        ("office кльомба abv.bg, тел. 0888 123 456", ["office@abv.bg"]),
        ("office клюмба mail . bg", ["office@mail.bg"]),
        ("info [маймунче] chitalishte [точка] bg", ["info@chitalishte.bg"]),
        ("info [ат] muzei [точка] bg", ["info@muzei.bg"]),
        # Romanian: arond = @, punct = .
        ("secretariat [arond] scoala1 [punct] ro", ["secretariat@scoala1.ro"]),
        ("contact arond yahoo punct com", ["contact@yahoo.com"]),
        ("ion at yahoo punct com", ["ion@yahoo.com"]),
        ("office <arond> scoala <punct> ro", ["office@scoala.ro"]),
        ("scrie-ne la info arond scoala.ro.", ["info@scoala.ro"]),
        ("office(at)primaria-x(punct)ro", ["office@primaria-x.ro"]),
    ],
)
def test_bg_gr_ro_obfuscations(text, expected):
    assert extract_emails(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # 'punct de lucru' (branch office) after a real address must not be glued on as a label
        ("Contact: office@firma.ro punct de lucru Cluj", ["office@firma.ro"]),
        ("Biroul: office@firma.ro, punct de lucru: Cluj", ["office@firma.ro"]),
        ("Ел. поща: office@chitalishte.bg точка за контакт", ["office@chitalishte.bg"]),
    ],
)
def test_prose_dot_words_after_real_addresses(text, expected):
    assert extract_emails(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Μια μαϊμού και ένα παπάκι στο πάρκο. τελεία.",
        "Info παπάκι στη λίμνη",
        "маймунка в зоопарка точка",
        "Детска работилница: маймунка от чорап",
        "info arond",
        "Punct de lucru: str. Unirii 5",
    ],
)
def test_prose_with_obfuscation_words_is_not_an_address(text):
    assert extract_emails(text) == []


@pytest.mark.parametrize(
    ("email", "people", "lang", "expected"),
    [
        # Bulgarian: Streamlined and legacy spellings, patronymic dropped, surname-first caps
        ("b.stoychev@muzei.bg", ["Борислав Христов Стойчев"], None, "Борислав Христов Стойчев"),
        ("b.stoichev@muzei.bg", ["Борислав Христов Стойчев"], None, "Борислав Христов Стойчев"),
        ("bstojchev@muzei.bg", ["Борислав Стойчев", "Мария Иванова"], None, "Борислав Стойчев"),
        ("hristov@muzei.bg", ["Петър Христов", "Мария Иванова"], "bg", "Петър Христов"),
        ("khristov@muzei.bg", ["Петър Христов", "Мария Иванова"], "bg", "Петър Христов"),
        ("maria.ivanova@abv.bg", ["Мария Иванова"], None, "Мария Иванова"),
        ("tsvetan.petrov@muzei.bg", ["Цветан Петров"], "bg", "Цветан Петров"),
        ("bstoychev@muzei.bg", ["СТОЙЧЕВ БОРИСЛАВ ХРИСТОВ"], None, "СТОЙЧЕВ БОРИСЛАВ ХРИСТОВ"),
        # Greek: ELOT, Greeklish, register order, everyday given names, the other gender's surname
        ("giorgos.papadopoulos@hotel.gr", ["ΠΑΠΑΔΟΠΟΥΛΟΣ ΓΕΩΡΓΙΟΣ"], None, "ΠΑΠΑΔΟΠΟΥΛΟΣ ΓΕΩΡΓΙΟΣ"),
        (
            "gpapadopoulos@hotel.gr",
            ["Γεώργιος Παπαδόπουλος", "Μαρία Παπαδοπούλου"],
            None,
            "Γεώργιος Παπαδόπουλος",
        ),
        (
            "m.papadopoulou@hotel.gr",
            ["Γεώργιος Παπαδόπουλος", "Μαρία Παπαδοπούλου"],
            None,
            "Μαρία Παπαδοπούλου",
        ),
        ("maria.papadopoulos@hotel.gr", ["Μαρία Παπαδοπούλου"], None, "Μαρία Παπαδοπούλου"),
        ("kostas.nikolaou@hotel.gr", ["Κωνσταντίνος Νικολάου"], None, "Κωνσταντίνος Νικολάου"),
        ("xristos.papas@hotel.gr", ["Χρήστος Παπάς"], None, "Χρήστος Παπάς"),
        ("papadopulos@hotel.gr", ["Νίκος Παπαδόπουλος", "Ελένη Γεωργίου"], None, "Νίκος Παπαδόπουλος"),
        # Romanian: folded diacritics, compound given names, register 'SURNAME GIVEN'
        ("ana-maria.stefanescu@scoala.ro", ["Ana-Maria Ștefănescu"], None, "Ana-Maria Ștefănescu"),
        ("anamaria.stefanescu@scoala.ro", ["ȘTEFĂNESCU ANA-MARIA"], "ro", "ȘTEFĂNESCU ANA-MARIA"),
        ("ipopescu@scoala.ro", ["POPESCU ION"], None, "POPESCU ION"),  # caps: either order
        ("ipopescu@scoala.ro", ["POPESCU ION"], "ro", "POPESCU ION"),
        ("i.popescu@scoala.ro", ["prof. POPESCU Ion"], None, "prof. POPESCU Ion"),
        ("stefan.tarau@scoala.ro", ["Ştefan Ţărău", "Ion Popescu"], None, "Ştefan Ţărău"),
        # no match / ambiguous
        ("info@hotel.gr", ["Γεώργιος Παπαδόπουλος"], None, None),
        ("maria@hotel.gr", ["Μαρία Παπαδοπούλου", "Μαρία Γεωργίου"], None, None),
    ],
)
def test_link_bg_gr_ro_names(email, people, lang, expected):
    assert link_email_to_names(email, people, lang=lang) == expected


def test_classify_passes_lang_to_linking():
    people = ["Цветан Петров"]
    assert classify_email("tsvetan.petrov@abv.bg", None, people, lang="bg").person == "Цветан Петров"
    c = classify_email("anamaria.stefanescu@yahoo.com", None, ["ȘTEFĂNESCU ANA-MARIA"], lang="ro")
    assert (c.email_class, c.person) == ("personal_freemail", "ȘTEFĂNESCU ANA-MARIA")
