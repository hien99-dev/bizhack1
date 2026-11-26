from __future__ import annotations

import phonenumbers
import pytest
from phonenumbers import PhoneNumberFormat, PhoneNumberType

from bizhack.normalise.phone import TARGET_REGIONS, find_phones, to_e164


@pytest.mark.parametrize(
    ("raw", "region", "expected"),
    [
        ("+385 1 4567 890", "HR", "+38514567890"),
        ("01 4567 890", "HR", "+38514567890"),
        ("01/4567-890", "hr", "+38514567890"),
        ("+385 (0)1 4567 890", "HR", "+38514567890"),
        ("00385 91 234 5678", "RS", "+385912345678"),  # international prefix overrides region
        ("tel:+385%201%204567%20890", None, "+38514567890"),
        ("011 3234567", "RS", "+381113234567"),
        ("064 123 4567", "RS", "+381641234567"),
        ("+382 20 234 567", "ME", "+38220234567"),
        ("067 123 456", "ME", "+38267123456"),
        ("061 123 456", "BA", "+38761123456"),
        ("070 123 456", "MK", "+38970123456"),
        ("041 123 456", "SI", "+38641123456"),
        ("069 123 4567", "AL", "+355691234567"),
        ("044 123 456", "XK", "+38344123456"),
    ],
)
def test_to_e164(raw: str, region: str | None, expected: str) -> None:
    assert to_e164(raw, region) == expected


@pytest.mark.parametrize("region", sorted(TARGET_REGIONS))
def test_example_numbers_round_trip(region: str) -> None:
    for kind in (PhoneNumberType.FIXED_LINE, PhoneNumberType.MOBILE):
        example = phonenumbers.example_number_for_type(region, kind)
        national = phonenumbers.format_number(example, PhoneNumberFormat.NATIONAL)
        assert to_e164(national, region) == phonenumbers.format_number(example, PhoneNumberFormat.E164)


@pytest.mark.parametrize("raw", ["", "   ", "abc", "123", "01 4567 890 123 456 789"])
def test_invalid_returns_none(raw: str) -> None:
    assert to_e164(raw, "HR") is None


def test_strict_vs_possible() -> None:
    assert to_e164("+382 20 123 456", "ME") is None  # unassigned range per metadata
    assert to_e164("+382 20 123 456", "ME", strict=False) == "+38220123456"


def test_national_number_without_region_is_none() -> None:
    assert to_e164("01 4567 890") is None


def test_find_phones() -> None:
    text = "Tel: 01/4567-890, fax 01 4567 891; mob 091 234 5678, opet 01 4567 890. OIB 12345678903"
    assert find_phones(text, "HR") == ["+38514567890", "+38514567891", "+385912345678"]
