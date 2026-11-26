"""Organisation keys for Bulgaria, Greece and Romania."""

from __future__ import annotations

import pytest

from bizhack.normalise import org_name_key


@pytest.mark.parametrize(
    ("name", "country", "key", "forms"),
    [
        # Bulgaria
        ("Пример ЕООД", "BG", "primer", ("eood",)),
        ("„Пример“ ООД", "BG", "primer", ("ood",)),
        ("Пример ЕАД", "BG", "primer", ("ead",)),
        ("Пример АД", "BG", "primer", ("ad",)),
        ("ЕТ „Иван Петров – 91“", "BG", "ivan petrov 91", ("et",)),
        ("СНЦ „Деца на България“", "BG", "detsa na bulgaria", ("snts",)),
        ("Сдружение с нестопанска цел „Шарено“", "BG", "shareno", ("snts",)),
        ("Пример КДА", "BG", "primer", ("kda",)),
        # Greece
        ("Παιδότοπος Χαρά Α.Ε.", "GR", "paidotopos chara", ("ae",)),
        ("ΠΑΙΔΟΤΟΠΟΣ ΧΑΡΑ ΑΕ", "GR", "paidotopos chara", ("ae",)),
        ("Ξενοδοχεία Αιγαίου Ε.Π.Ε.", "GR", "xenodocheia aigaiou", ("epe",)),
        ("Kids Fun Ι.Κ.Ε.", "GR", "kids fun", ("ike",)),
        ("Kids Fun Μονοπρόσωπη Ι.Κ.Ε.", "GR", "kids fun", ("ike", "monoprosopi")),
        ("Παπαδόπουλος & Σια Ο.Ε.", "GR", "papadopoulos sia", ("oe",)),
        ("Παπαδόπουλος Ε.Ε.", "GR", "papadopoulos", ("ee",)),
        ("ΑΜΚΕ Παιδί και Οικογένεια", "GR", "paidi kai oikogeneia", ("amke",)),
        (
            "Οργανισμός Πολιτισμού Δήμου Αθηναίων Ν.Π.Δ.Δ.",
            "GR",
            "organismos politismou dimou athinaion",
            ("npdd",),
        ),
        ("Ν.Π.Ι.Δ. Παιδικοί Σταθμοί", "GR", "paidikoi stathmoi", ("npid",)),
        ("Πολιτιστικός Σύλλογος Αθηνών", "GR", "politistikos syllogos athinon", ("syllogos",)),
        ("Αθλητικό Σωματείο Νίκη", "GR", "athlitiko somateio niki", ("somateio",)),
        ("Κέντρο Δημιουργικής Απασχόλησης Παιδιών Ουράνιο Τόξο", "GR", "kdap ouranio toxo", ("kdap",)),
        ("KΔΑΠ «Ουράνιο Τόξο»", "GR", "kdap ouranio toxo", ("kdap",)),  # Latin K homoglyph
        # Romania
        ("S.C. Exemplu Kids S.R.L.", "RO", "exemplu kids", ("srl", "sc")),
        ("SC EXEMPLU SRL", "RO", "exemplu", ("srl", "sc")),
        ("Exemplu S.R.L.-D", "RO", "exemplu", ("srld",)),
        ("Exemplu S.A.", "RO", "exemplu", ("sa",)),
        ("POPESCU ION PFA", "RO", "popescu ion", ("pfa",)),
        ("POPESCU ION PERSOANĂ FIZICĂ AUTORIZATĂ", "RO", "popescu ion", ("pfa",)),
        ("POPESCU ION II", "RO", "popescu ion", ("ii",)),
        ("POPESCU ION ÎNTREPRINDERE INDIVIDUALĂ", None, "popescu ion", ("ii",)),
        ("POPESCU IF", "RO", "popescu", ("if",)),
        ("LAZA MARIAN PF", "RO", "laza marian", ("pf",)),
        ("ONG Salvați Copiii", "RO", "salvati copiii", ("ong",)),
        ("Asociația Copiii Veseli", "RO", "asociatia copiii veseli", ("asociatie",)),
        ("ASOCIAŢIA COPIII VESELI", None, "asociatia copiii veseli", ("asociatie",)),
        ("Fundația Prietenii Copiilor", "RO", "fundatia prietenii copiilor", ("fundatie",)),
    ],
)
def test_legal_forms(name: str, country: str | None, key: str, forms: tuple[str, ...]) -> None:
    result = org_name_key(name, country)
    assert result.key == key
    assert result.legal_forms == forms


def test_ambiguous_romanian_forms_need_country() -> None:
    assert org_name_key("Papa Ioan Paul II").key == "papa ioan paul ii"
    assert org_name_key("Papa Ioan Paul II", "HR").legal_forms == ()
    assert org_name_key("SC Gimn. Nr. 1", "RO").key == "sc gimn nr 1"  # no company suffix: 'sc' stays


def test_chitalishte_variants_share_key() -> None:
    keys = {
        org_name_key(n, c).key
        for n, c in [
            ("НЧ „Просвета 1910“", "BG"),
            ("Н.Ч. „Просвета 1910“", "BG"),
            ("Народно читалище „Просвета 1910“", "BG"),
            ("Народно читалище „Просвета 1910“", None),  # щ marks Bulgarian
            ("NARODNO CHITALISHTE PROSVETA 1910", None),  # register Latin name
        ]
    }
    assert keys == {"chitalishte prosveta 1910"}
    assert org_name_key("НЧ „Просвета 1910“", "BG").legal_forms == ("nch",)


@pytest.mark.parametrize(
    ("a", "b", "key"),
    [
        ("75 ОУ „Тодор Каблешков“", "75 Основно училище „Тодор Каблешков“", "75 ou todor kableshkov"),
        ("ДГ № 5 „Слънце“", "Детска градина № 5 „Слънце“", "dg nr 5 slantse"),
        ("ЦДГ № 5 „Слънце“", "ДГ № 5 „Слънце“", "dg nr 5 slantse"),
        ("СУ „Христо Ботев“", "Средно училище „Христо Ботев“", "su hristo botev"),
        ("ПГ по туризъм", "Професионална гимназия по туризъм", "pg po turizam"),
        (
            "ПМГ „Акад. Никола Обрешков“",
            "Природо-математическа гимназия „Акад. Никола Обрешков“",
            "pmg akad nikola obreshkov",
        ),
    ],
)
def test_bulgarian_school_abbreviations(a: str, b: str, key: str) -> None:
    assert org_name_key(a, "BG").key == org_name_key(b, "BG").key == key


@pytest.mark.parametrize(
    ("a", "b", "key"),
    [
        ("Școala Gimnazială nr. 1 Abrud", "ŞC. GIMN. NR. 1 ABRUD", "sc gimn nr 1 abrud"),
        ("Școala Gimnazială Numărul 1 Abrud", "Scoala Gimnaziala Nr.1 Abrud", "sc gimn nr 1 abrud"),
        (
            "Liceul Teoretic „Horea, Cloșca și Crișan”",
            'LIC. TEOR. "HOREA, CLOŞCA ŞI CRIŞAN"',
            "lic teor horea closca si crisan",
        ),
        ("Liceul Tehnologic Abrud", "LIC TEH ABRUD", "lic tehn abrud"),
        ("Colegiul Național Mihai Eminescu", "CN Mihai Eminescu", "cn mihai eminescu"),
        ("Grădinița cu Program Prelungit nr. 3", "GPP NR. 3", "gpp nr 3"),
        ("Grădinița cu Program Normal nr. 2", "GRĂD. P.N. NR. 2", "gpn nr 2"),
        ("Clubul Sportiv Școlar Alba", "CSS Alba", "css alba"),
        ("Muzeului Județean Alba", "Muzeul Județean Alba", "muzeul judetean alba"),
    ],
)
def test_romanian_institution_abbreviations(a: str, b: str, key: str) -> None:
    assert org_name_key(a, "RO").key == org_name_key(b, "RO").key == key


def test_acronyms_skip_new_stopwords() -> None:
    assert org_name_key("Casa de Cultură a Sindicatelor", "RO").acronyms == ("ccs", "cdcas")
    assert org_name_key("Πολιτιστικός Σύλλογος Αθηνών και Πειραιά", "GR").acronym == "psap"


def test_existing_keys_unchanged() -> None:
    assert org_name_key("Hoteli Maestral d.d.", "HR").legal_forms == ("dd",)
    assert org_name_key("АД Пример", "MK").key == "ad primer"
    assert org_name_key("ООУ „Гоце Делчев“", "MK").key == "oou goce delcev"
