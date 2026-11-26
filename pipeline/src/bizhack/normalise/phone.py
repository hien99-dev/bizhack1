"""Phone numbers to E.164 via libphonenumber (RS, HR, ME, BA, MK, SI, AL, XK, BG, GR, RO and others)."""

from __future__ import annotations

import re
from urllib.parse import unquote

import phonenumbers
from phonenumbers import Leniency, PhoneNumberFormat

TARGET_REGIONS: frozenset[str] = frozenset({"RS", "HR", "ME", "BA", "MK", "SI", "AL", "XK", "BG", "GR", "RO"})

_TEL_PREFIX_RE = re.compile(r"^\s*(?:tel|callto)\s*:\s*/*", re.I)
_TRUNK_ZERO_RE = re.compile(r"^(\s*(?:\+|00)\s*\d{1,3}[\s.-]*)\(\s*0\s*\)")  # '+385 (0)1 ...'


def _region(default_region: str | None) -> str | None:
    return default_region.strip().upper() if default_region else None


def to_e164(raw: str, default_region: str | None = None, *, strict: bool = True) -> str | None:
    """'01 4567 890' + 'HR' -> '+38514567890'. None when unparseable or not a valid number.

    Accepts tel: links, 00-prefixed international numbers and the '+385 (0)1' trunk-zero style.
    strict=False accepts numbers that are merely possible (length-valid) for the region, for ranges
    newer than libphonenumber's metadata.
    """
    if not raw or not raw.strip():
        return None
    cleaned = _TRUNK_ZERO_RE.sub(r"\1", _TEL_PREFIX_RE.sub("", unquote(raw)))
    try:
        num = phonenumbers.parse(cleaned, _region(default_region))
    except phonenumbers.NumberParseException:
        return None
    ok = phonenumbers.is_valid_number(num) if strict else phonenumbers.is_possible_number(num)
    return phonenumbers.format_number(num, PhoneNumberFormat.E164) if ok else None


def find_phones(text: str, default_region: str | None = None) -> list[str]:
    """All valid phone numbers in free text as unique E.164 strings, in order of appearance."""
    found = phonenumbers.PhoneNumberMatcher(text, _region(default_region), leniency=Leniency.VALID)
    seen = (phonenumbers.format_number(m.number, PhoneNumberFormat.E164) for m in found)
    return list(dict.fromkeys(seen))
