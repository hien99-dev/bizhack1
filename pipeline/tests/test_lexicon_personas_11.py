"""Persona packs for the eight added countries (BA, MK, SI, AL, XK, BG, GR, RO): titles, tiers, gendered
and script variants, native-review corrections and excluded titles."""

from __future__ import annotations

import pytest

from bizhack.lexicon import PersonaPack, default_lexicon_dir, load_personas

ALL = ["RS", "HR", "ME", "BA", "MK", "SI", "AL", "XK", "BG", "GR", "RO"]


@pytest.fixture(scope="module")
def personas() -> PersonaPack:
    return load_personas(default_lexicon_dir() / "personas.yaml")


def test_all_eleven_countries_have_tiered_packs(personas: PersonaPack) -> None:
    assert set(personas.countries) == set(ALL)
    for code in ALL:
        pack = personas.countries[code]
        tiers = {p.tier for p in pack.personas.values()}
        assert tiers == {"T1", "T2", "T3"}, code
        assert pack.personas["head"].tier == "T1"
        assert pack.excluded_titles, code


@pytest.mark.parametrize(
    ("country", "role", "persona", "tier"),
    [
        # BG (chitalishta, schools, museums, municipalities)
        ("BG", "Председател на Настоятелство", "chitalishte_chair", "T1"),
        ("BG", "ПРЕДСЕДАТЕЛ НА ЧИТАЛИЩНОТО НАСТОЯТЕЛСТВО", "chitalishte_chair", "T1"),
        ("BG", "Секретар на читалището", "secretary", "T1"),
        ("BG", "Длъжност: Секретар", "secretary", "T1"),
        ("BG", "Директор на ДГ „Слънце“", "head", "T1"),
        ("BG", "директорка", "head", "T1"),
        ("BG", "и.д. директор", "head", "T1"),
        ("BG", "Уредник", "curator", "T1"),
        ("BG", "Главен уредник", "curator", "T1"),
        ("BG", "Уредник образователни програми", "museum_educator", "T2"),
        ("BG", "Заместник-директор по учебната дейност", "deputy_head", "T2"),
        ("BG", "ЗДУД", "deputy_head", "T2"),
        ("BG", "Кмет на Община Шумен", "mayor", "T1"),
        ("BG", "заместник-кмет по култура", "deputy_mayor", "T1"),
        ("BG", "Председател на Управителния съвет", "association_head", "T1"),
        ("BG", "Художествен ръководител", "program_events", "T2"),
        ("BG", "Ръководител на ДЮШ", "program_events", "T2"),
        ("BG", "Директор на дирекция „Хуманитарни дейности“", "department_head", "T2"),
        ("BG", "секретарка", "staff", "T3"),  # office assistant, never the chitalishte secretary
        ("BG", "Екскурзовод", "staff", "T3"),
        # GR
        ("GR", "Δήμαρχος", "mayor", "T1"),
        ("GR", "ΑΝΤΙΔΗΜΑΡΧΟΣ ΠΑΙΔΕΙΑΣ", "deputy_mayor", "T1"),
        ("GR", "Αναπληρωτής Δήμαρχος", "deputy_mayor", "T1"),
        ("GR", "Εντεταλμένος Δημοτικός Σύμβουλος", "deputy_mayor", "T1"),
        ("GR", "Πρόεδρος Δ.Σ.", "association_head", "T1"),
        ("GR", "Διευθυντής", "head", "T1"),
        ("GR", "Διευθύντρια", "head", "T1"),
        ("GR", "του Διευθυντή", "head", "T1"),
        ("GR", "Προϊσταμένη Νηπιαγωγείου", "head", "T1"),
        ("GR", "Προϊστάμενος Τμήματος Πολιτισμού", "department_head", "T2"),
        ("GR", "Υπεύθυνος Εκδηλώσεων", "program_events", "T2"),
        ("GR", "Υπεύθυνη εκδηλώσεων", "program_events", "T2"),
        ("GR", "Υπεύθυνος Επικοινωνίας", "marketing_pr", "T2"),
        ("GR", "Υποδιευθύντρια", "deputy_head", "T2"),
        ("GR", "Μουσειοπαιδαγωγός", "museum_educator", "T2"),
        ("GR", "Επιστημονικά Υπεύθυνη ΚΔΑΠ", "head", "T1"),
        ("GR", "Πρόεδρος Δημοτικού Συμβουλίου", "council_member", "T3"),
        # RO (+ Hungarian minority titles)
        ("RO", "Director", "head", "T1"),
        ("RO", "Directoare", "head", "T1"),
        ("RO", "Directorul școlii", "head", "T1"),
        ("RO", "Director adjunct", "deputy_head", "T2"),
        ("RO", "Manager", "head", "T1"),
        ("RO", "Președinte", "association_head", "T1"),
        ("RO", "Președinta asociației", "association_head", "T1"),
        ("RO", "Administrator", "head", "T1"),
        ("RO", "Coordonator programe", "program_events", "T2"),
        ("RO", "Coordonatoare programe educaționale", "program_events", "T2"),
        ("RO", "Responsabil evenimente", "program_events", "T2"),
        ("RO", "Responsabilă evenimente", "program_events", "T2"),
        ("RO", "Muzeograf educație muzeală", "museum_educator", "T2"),
        ("RO", "Muzeograf", "staff", "T3"),  # a job grade, not a role
        ("RO", "Bibliotecar", "librarian", "T2"),
        ("RO", "Bibliotecară secția pentru copii", "children_librarian", "T2"),
        ("RO", "Primar", "mayor", "T1"),
        ("RO", "Viceprimar", "deputy_mayor", "T1"),
        ("RO", "Coordonator de structură", "unit_coordinator", "T2"),
        ("RO", "igazgató", "head", "T1"),
        ("RO", "polgármester", "mayor", "T1"),
        ("RO", "marketingvezető", "marketing_pr", "T2"),
        # SI
        ("SI", "Ravnatelj", "head", "T1"),
        ("SI", "ravnateljica", "head", "T1"),
        ("SI", "Direktorica", "head", "T1"),
        ("SI", "Vodja programa", "program_events", "T2"),
        ("SI", "Predsednik društva", "association_head", "T1"),
        ("SI", "Pomočnica ravnatelja", "deputy_head", "T2"),
        ("SI", "županja", "mayor", "T1"),
        # MK (+ Albanian)
        ("MK", "Директор", "head", "T1"),
        ("MK", "Претседател", "association_head", "T1"),
        ("MK", "Менаџер", "manager", "T2"),
        ("MK", "Координатор", "program_events", "T2"),
        ("MK", "Градоначалник", "mayor", "T1"),
        ("MK", "drejtoreshë", "head", "T1"),
        # AL / XK
        ("AL", "Drejtor", "head", "T1"),
        ("AL", "Drejtoreshë", "head", "T1"),
        ("AL", "Kryetar", "association_head", "T1"),
        ("AL", "Kryetare", "association_head", "T1"),
        ("AL", "Kryetar i Bashkisë", "mayor", "T1"),
        ("AL", "Menaxher", "manager", "T2"),
        ("AL", "Koordinator", "program_events", "T2"),
        ("XK", "Drejtoreshë", "head", "T1"),
        ("XK", "Kryetare e Komunës", "mayor", "T1"),
        ("XK", "Menaxhere", "manager", "T2"),
        ("XK", "Koordinatore", "program_events", "T2"),
        ("XK", "Директор", "head", "T1"),
        # BA
        ("BA", "Direktorica", "head", "T1"),
        ("BA", "Ravnatelj", "head", "T1"),
        ("BA", "Predsjednik", "association_head", "T1"),
        ("BA", "Предсједник", "association_head", "T1"),
        ("BA", "Sekretar", "secretary", "T1"),
        ("BA", "Načelnik općine", "mayor", "T1"),
        ("BA", "načelnik", "department_head", "T2"),
    ],
)
def test_new_persona_titles(personas: PersonaPack, country: str, role: str, persona: str, tier: str) -> None:
    m = personas.match_title(country, role)
    assert m is not None, role
    assert (m.persona_key, m.tier) == (persona, tier), role


@pytest.mark.parametrize(
    ("country", "role"),
    [
        ("BG", "Аниматор"),
        ("BG", "Прокурист"),
        ("BG", "Ликвидатор"),
        ("GR", "Με εξουσιοδότηση Δημάρχου"),
        ("GR", "Εκκαθαριστής"),
        ("RO", "administrator judiciar"),
        ("RO", "Consilier școlar"),
        ("RO", "Diriginte"),
        ("RO", "Conservator"),
        ("SI", "animatorka"),
        ("AL", "animatore"),
        ("XK", "animator"),
        ("MK", "аниматор"),
        ("BA", "animatorica"),
    ],
)
def test_excluded_titles(personas: PersonaPack, country: str, role: str) -> None:
    assert personas.match_title(country, role) is None


def test_original_packs_unchanged(personas: PersonaPack) -> None:
    rs = personas.countries["RS"]
    assert rs.excluded_titles == ["animator", "animatorka", "аниматор", "аниматорка"]
    assert personas.match_title("RS", "Urednica dečjeg programa").persona_key == "program_events"
    assert personas.match_title("HR", "Ravnateljica").persona_key == "head"
    assert personas.match_title("ME", "Предсједник").persona_key == "association_head"
