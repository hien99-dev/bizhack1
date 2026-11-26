"""Discovery areas in the country packs (lexicons/countries.yaml `areas`)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from bizhack.countries import Area, check_country_packs, get_pack, load_country_file, load_country_packs
from bizhack.normalise import detect_script, to_latin

PACKS = load_country_packs()


def test_every_pack_has_10_to_25_areas() -> None:
    assert set(PACKS) == {"RS", "HR", "BA", "ME", "MK", "SI", "AL", "XK", "BG", "GR", "RO"}
    for code, pack in PACKS.items():
        assert 10 <= len(pack.areas) <= 25, code
    assert check_country_packs() == []


@pytest.mark.parametrize("code", sorted(PACKS))
def test_area_names_are_in_the_right_scripts(code: str) -> None:
    pack = PACKS[code]
    keys = [a.key for a in pack.areas]
    assert len(keys) == len(set(keys))
    for area in pack.areas:
        assert detect_script(area.native) == pack.main_script, area
        assert detect_script(area.latn) == "Latn" and detect_script(area.en) == "Latn", area
        if pack.main_script != "Latn":  # the Latin form is the library's transliteration
            assert to_latin(area.native, pack.normalise_lang) == area.latn, area


def test_capitals_come_first() -> None:
    first = {code: pack.areas[0].key for code, pack in PACKS.items()}
    assert first == {
        "RS": "beograd", "HR": "zagreb", "BA": "sarajevo", "ME": "podgorica", "MK": "skopje",
        "SI": "ljubljana", "AL": "tirane", "XK": "prishtine", "BG": "sofia", "GR": "athina",
        "RO": "bucuresti",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("code", "name", "key"),
    [
        ("RS", "Нови Сад", "novi_sad"),
        ("RS", "novi sad", "novi_sad"),
        ("RS", "Újvidék", "novi_sad"),
        ("RS", "Belgrade", "beograd"),
        ("RS", "beograd", "beograd"),
        ("RS", "Nis", "nis"),  # folded spelling of Niš
        ("XK", "Приштина", "prishtine"),
        ("XK", "Pristina", "prishtine"),
        ("XK", "Peć", "peje"),
        ("GR", "Αθήνα", "athina"),
        ("GR", "Athens", "athina"),
        ("BG", "Велико Търново", "veliko_tarnovo"),
        ("RO", "Kolozsvár", "cluj_napoca"),
        ("RO", "Timisoara", "timisoara"),
        ("MK", "Shkup", "skopje"),
        ("BA", "Бања Лука", "banja_luka"),
    ],
)
def test_area_lookup_by_any_name(code: str, name: str, key: str) -> None:
    assert get_pack(code).area(name).key == key


def test_unknown_area_and_top_areas() -> None:
    rs = get_pack("RS")
    with pytest.raises(ValueError, match="no area"):
        rs.area("Atlantis")
    assert [a.key for a in rs.top_areas(2)] == ["beograd", "novi_sad"]
    assert rs.top_areas(0) == []
    assert rs.area("novi_sad").names == ["Нови Сад", "Novi Sad", "Újvidék"]


def test_romanian_areas_use_comma_below() -> None:
    names = [n for a in PACKS["RO"].areas for n in a.names]
    assert all("ş" not in n and "ţ" not in n for n in names)  # no cedilla ş / ţ
    assert "București" in names and "Timișoara" in names


def _write(tmp_path: Path, mutate) -> Path:
    data = yaml.safe_load((Path(__file__).resolve().parents[2] / "lexicons" / "countries.yaml").read_text())
    mutate(data["countries"])
    path = tmp_path / "countries.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("mutate", "msg"),
    [
        (lambda c: c["RS"]["areas"].append(dict(c["RS"]["areas"][0])), "duplicate"),
        (
            lambda c: c["RS"]["areas"].append({"key": "x", "en": "X", "native": "Xyz", "latn": "Xyz"}),
            "main script",
        ),
        (
            lambda c: c["RS"]["areas"].append({"key": "Bad Key", "en": "A", "native": "Аа", "latn": "Aa"}),
            "snake_case",
        ),
        (
            lambda c: c["RS"]["areas"].append({"key": "y", "en": "Ниш", "native": "Ниш", "latn": "Nis"}),
            "Latin",
        ),
        (
            lambda c: c["RS"]["areas"].append(
                {"key": "z", "en": "Zz", "native": "Зз", "latn": "Zz", "alt": ["Niš"]}
            ),
            "belongs to both",
        ),
        (
            lambda c: c["GR"]["areas"].append(
                {"key": "q", "en": "Q", "native": "Ωω", "latn": "Q", "alt": ["Щ"]}
            ),
            "foreign",
        ),
    ],
)
def test_area_validation(tmp_path: Path, mutate, msg: str) -> None:
    with pytest.raises(ValueError, match=msg):
        load_country_file(_write(tmp_path, mutate))


def test_areas_are_optional(tmp_path: Path) -> None:
    def drop(c: dict) -> None:
        del c["SI"]["areas"]

    packs = load_country_file(_write(tmp_path, drop)).countries
    assert packs["SI"].areas == [] and packs["RS"].areas
    assert Area(key="a", en="A", native="A", latn="A").names == ["A"]
