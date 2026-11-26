"""S9 people: named decision-makers from org pages and social bios, mapped to personas + tiers."""

from __future__ import annotations

from .extract import (
    PersonCandidate,
    dedupe,
    default_personas,
    mentions_title,
    people_sections,
    postprocess,
    render_bundle,
    select_lines,
)
from .repo import load_social_bios, upsert_person
from .schema import PeopleOut, PersonOut
from .stage import PROMPT_NAME, ROUTE, PeopleOutcome, extract_people, process_people

__all__ = [
    "PROMPT_NAME",
    "ROUTE",
    "PeopleOut",
    "PeopleOutcome",
    "PersonCandidate",
    "PersonOut",
    "default_personas",
    "dedupe",
    "extract_people",
    "load_social_bios",
    "mentions_title",
    "people_sections",
    "postprocess",
    "process_people",
    "render_bundle",
    "select_lines",
    "upsert_person",
]
