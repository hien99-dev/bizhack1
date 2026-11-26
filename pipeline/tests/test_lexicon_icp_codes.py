"""icp_nace.yaml additions: BG KID-2008/2025, GR KAD 2008/2025 and RO CAEN Rev.2/Rev.3 national codes,
BG/GR/RO name terms, and the childrens_centre ICP. Existing selectors stay unchanged."""

from __future__ import annotations

from functools import cache

import pytest
from pydantic import ValidationError

from bizhack.lexicon import IcpEntry, IcpMap, default_lexicon_dir, load_icp_map

SEED_ICPS = {
    "kindergarten", "primary_school", "secondary_school", "library", "museum", "cultural_centre",
    "sports_facility", "sports_club", "amusement_park", "play_centre", "hotel", "restaurant", "shopping_mall",
    "municipality", "ngo_association",
}  # fmt: skip


@cache
def _icp() -> IcpMap:
    return load_icp_map(default_lexicon_dir() / "icp_nace.yaml")


def test_every_icp_has_bg_gr_ro_codes() -> None:
    icps = _icp().icps
    assert SEED_ICPS | {"childrens_centre"} == set(icps)
    for key, e in icps.items():
        assert set(e.national_codes) == {"BG", "GR", "RO"}, key
        assert set(e.national_codes["BG"].versions) == {"kid2008", "kid2025"}
        assert set(e.national_codes["GR"].versions) == {"kad2008", "kad2025"}
        assert set(e.national_codes["RO"].versions) == {"rev2", "rev3"}
        assert e.national_codes["RO"].scheme == "CAEN"
        # RO Rev.2 / BG KID-2008 contain the NACE Rev. 2 classes (RO without the dot); kindergartens
        # add 88.91 day-care (creșe, βρεφονηπιακοί σταθμοί) for RO and GR
        assert {c.replace(".", "") for c in e.nace} <= set(e.national_codes["RO"].versions["rev2"])
        assert e.national_codes["BG"].versions["kid2008"] == e.nace


@pytest.mark.parametrize(
    ("icp", "rev2", "rev3"),
    [
        ("museum", ["9102"], ["9121"]),
        ("library", ["9101"], ["9111"]),
        ("cultural_centre", ["9004"], ["9031"]),
        ("restaurant", ["5610"], ["5611"]),
        ("kindergarten", ["8510", "8891"], ["8510", "8891"]),
        ("hotel", ["5510"], ["5510"]),
    ],
)
def test_romanian_caen_dual_codes(icp: str, rev2: list[str], rev3: list[str]) -> None:
    e = _icp().icps[icp]
    assert e.activity_codes("RO", "rev2") == rev2
    assert e.activity_codes("ro", "rev3") == rev3
    assert e.activity_codes("RO") == list(dict.fromkeys(rev2 + rev3))


def test_nace_21_codes_for_bg_and_gr() -> None:
    icps = _icp().icps
    assert icps["museum"].activity_codes("BG", "kid2025") == ["91.21"]
    assert icps["library"].activity_codes("GR", "kad2025") == ["91.11"]
    assert icps["museum"].activity_codes("GR") == ["91.02", "91.21"]  # accept both code sets
    assert "9111" in icps["library"].national_codes["RO"].notes  # version collision documented


def test_activity_codes_fallback_and_errors() -> None:
    e = _icp().icps["museum"]
    assert e.activity_codes("HR") == ["91.02"]  # no national codes -> NACE
    with pytest.raises(ValueError, match="no 'rev9' codes"):
        e.activity_codes("RO", "rev9")


def test_national_code_validation() -> None:
    base = {"label": "x", "icp_class": "public", "nace": ["91.02"]}
    ok = IcpEntry.model_validate(
        {**base, "national_codes": {"ro": {"scheme": "CAEN", "versions": {"rev3": ["9121"]}}}}
    )
    assert list(ok.national_codes) == ["RO"]
    with pytest.raises(ValidationError, match="national codes must look like"):
        IcpEntry.model_validate(
            {**base, "national_codes": {"RO": {"scheme": "CAEN", "versions": {"rev3": ["91a"]}}}}
        )
    with pytest.raises(ValidationError, match="at least one version"):
        IcpEntry.model_validate({**base, "national_codes": {"RO": {"scheme": "CAEN", "versions": {}}}})
    with pytest.raises(ValidationError, match="alpha-2"):
        IcpEntry.model_validate(
            {**base, "national_codes": {"ROU": {"scheme": "CAEN", "versions": {"rev3": ["9121"]}}}}
        )


@pytest.mark.parametrize(
    ("icp", "name"),
    [
        ("cultural_centre", "НЧ „Просвета-1928“"),
        ("cultural_centre", "Народно читалище „Братство 1869“"),
        ("cultural_centre", "Căminul Cultural Săliștea"),
        ("primary_school", "75 ОУ „Тодор Каблешков“"),
        ("primary_school", "Școala Gimnazială nr. 1 Abrud"),
        ("primary_school", "2ο Δημοτικό Σχολείο Περιστερίου"),
        ("kindergarten", "Grădinița cu Program Prelungit nr. 5"),
        ("kindergarten", "ДГ № 12 „Слънце“"),
        ("kindergarten", "1ο Νηπιαγωγείο Καρδίτσας"),
        ("museum", "Μουσείο Ακρόπολης"),
        ("museum", "Muzeul Național al Satului"),
        ("museum", "Регионален исторически музей Русе"),
        ("library", "Biblioteca Județeană Cluj"),
        ("sports_club", "Clubul Sportiv Școlar Alba Iulia"),
        ("shopping_mall", "Мол София"),
        ("municipality", "Δήμος Αθηναίων"),
        ("municipality", "Primăria Municipiului Cluj-Napoca"),
        ("ngo_association", "Сдружение „Деца и родители“"),
        ("ngo_association", "Πολιτιστικός Σύλλογος Καρδίτσας"),
        ("childrens_centre", "Palatul Copiilor Craiova"),
        ("childrens_centre", "ΚΔΑΠ Ουράνιο Τόξο"),
        ("childrens_centre", "ЦПЛР – ОДК Шумен"),
    ],
)
def test_new_name_terms(icp: str, name: str) -> None:
    assert _icp().icps[icp].matches_name(name), name


def test_seed_selectors_unchanged() -> None:
    icps = _icp().icps
    mall = icps["shopping_mall"]
    assert mall.nace == ["68.20"] and mall.nace_too_broad
    assert mall.dataforseo_categories == ["shopping_mall", "shopping_center"]
    assert not mall.matches_name("Tcentar d.o.o.")
    assert icps["museum"].osm_tags == ["tourism=museum"]
    assert sum(e.nace_too_broad for e in icps.values()) == 1
    assert icps["childrens_centre"].icp_class == "mixed" and not icps["childrens_centre"].nace_too_broad
