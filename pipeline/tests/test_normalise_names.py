from __future__ import annotations

import pytest

from bizhack.normalise.names import digraph_key, name_keys, split_person_name


def test_name_keys_serbian_cyrillic() -> None:
    assert name_keys("Ђорђе Живковић") == {
        "name_latn": "Đorđe Živković",
        "key_ascii_dj": "djordje zivkovic",
        "key_ascii_d": "dorde zivkovic",
        "key_digraph": "djordje zhivkovic",
    }


def test_name_keys_cyrillic_latin_twins() -> None:
    assert name_keys("Ђорђе Живковић") == name_keys("Đorđe Živković")


def test_name_keys_macedonian() -> None:
    keys = name_keys("Ѓорѓи Џонов", "mk")
    assert keys["name_latn"] == "Gjorgji Džonov"
    assert keys["key_ascii_dj"] == "gjorgji dzonov"
    assert keys["key_digraph"] == "gjorgji dzhonov"
    assert name_keys("Ѓорѓи Џонов") == keys  # auto table agrees with mk


def test_name_keys_whitespace_and_montenegrin() -> None:
    keys = name_keys("  С́ено   Ђурић ", "me")
    assert keys["name_latn"] == "Śeno Đurić"
    assert keys["key_ascii_d"] == "seno duric"


def test_digraph_key() -> None:
    assert digraph_key("Šešelj Čolić") == "sheshelj cholic"
    assert digraph_key("Ќосе") == "kjose"


@pytest.mark.parametrize(
    ("full", "expected"),
    [
        ("Ivan Horvat", ("Ivan", "Horvat")),
        ("Ana Marija Horvat", ("Ana", "Marija Horvat")),
        ("prof. dr. sc. Ivan Horvat", ("Ivan", "Horvat")),
        ("mr.sc. Ana Kovač, dipl. oec.", ("Ana", "Kovač")),
        ("Ivan Horvat, prof.", ("Ivan", "Horvat")),
        ("Horvat, Ivan", ("Ivan", "Horvat")),
        ("Ivan Horvat, ravnatelj", ("Ivan", "Horvat")),
        ("др Петар Петровић", ("Петар", "Петровић")),
        ("Madonna", ("Madonna", "")),
        ("   ", ("", "")),
    ],
)
def test_split_person_name(full: str, expected: tuple[str, str]) -> None:
    assert split_person_name(full) == expected
