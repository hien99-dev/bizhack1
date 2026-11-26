"""S9 people: title-gated text selection, verified post-processing, persona mapping, LLM via respx."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import httpx
import respx

from bizhack.crawl import extract_page
from bizhack.gateway import Gateway, InMemoryLedger, RouteTable
from bizhack.gateway.adapters.openrouter import OpenRouterAdapter
from bizhack.people import (
    PeopleOut,
    dedupe,
    default_personas,
    extract_people,
    mentions_title,
    people_sections,
    postprocess,
    select_lines,
)
from bizhack.qualify import OrgContext, Source

FIX = Path(__file__).parent / "fixtures"
ZEKA = "https://igraonica-zeka.rs"
PACK = default_personas()
ORG = OrgContext(org_id=uuid4(), name="Igraonica Zeka", country="RS", icp="play_centre")


def zeka_sources() -> list[Source]:
    out = []
    for name, path, kind in (
        ("home", "/", "home"),
        ("kontakt", "/kontakt", "contact"),
        ("o-nama", "/o-nama", "about"),
    ):
        ex = extract_page((FIX / "crawl" / "zeka" / f"{name}.html").read_text(), ZEKA + path, region="RS")
        out.append(Source(url=ZEKA + path, text=ex.text, kind=kind))
    return out


def people_fixture() -> PeopleOut:
    return PeopleOut.model_validate_json((FIX / "people" / "zeka_people.json").read_text())


def test_title_detection_ignores_excluded_titles() -> None:
    assert mentions_title(PACK, "RS", "Vlasnica igraonice: Milica Jovanović")
    assert mentions_title(PACK, "RS", "Директорка Јелена Марковић")
    assert not mentions_title(PACK, "RS", "Animator: Stefan Ilić")  # excluded title only
    assert not mentions_title(PACK, "RS", "Radno vreme od 9 do 21h")
    assert not mentions_title(PACK, "ZZ", "direktor")


def test_select_lines_keeps_context_and_marks_gaps() -> None:
    lines = ["Vlasnik: Petar Kovač", "", "Cenovnik", "Bazen", "Parking", "Lavirint", "Tobogan", "Sauna",
             "Direktor: Marko Marić", "Kraj"]  # fmt: skip
    body = select_lines("\n".join(lines), PACK, "RS")
    assert body.splitlines() == [
        "Vlasnik: Petar Kovač", "Cenovnik", "[...]", "Tobogan", "Sauna", "Direktor: Marko Marić", "Kraj",
    ]  # fmt: skip


def test_people_sections_prefer_contact_pages_and_skip_titleless_text() -> None:
    sections = people_sections(zeka_sources(), PACK, "RS")
    assert [s.kind for s, _ in sections] == ["contact", "about"]  # home has no title line
    assert "Vlasnica igraonice: Milica Jovanović" in sections[0][1]
    assert (
        people_sections([Source(url="https://x.rs/", text="Samo cenovnik i radno vreme.")], PACK, "RS") == []
    )


def test_postprocess_verifies_maps_personas_and_dedupes() -> None:
    sources = [s for s, _ in people_sections(zeka_sources(), PACK, "RS")]
    people = postprocess(
        people_fixture(), sources, country="RS", pack=PACK, org_name="Igraonica Zeka", lang="sr"
    )
    by_name = {p.full_name: p for p in people}
    assert set(by_name) == {
        "Milica Jovanović",
        "Ana Petrović",
        "Stefan Ilić",
    }  # Perić invented, org name dropped
    milica = by_name["Milica Jovanović"]
    assert (milica.persona_key, milica.role_tier) == ("owner", "T1")
    assert milica.email == "milica.jovanovic@igraonica-zeka.rs"
    assert milica.name_key == "milica jovanovic" and milica.source_type == "org_site"
    ana = by_name["Ana Petrović"]
    assert (ana.persona_key, ana.role_tier) == ("playroom_manager", "T2")
    assert by_name["Stefan Ilić"].persona_key is None  # animators are never contact targets
    assert people[0].full_name == "Milica Jovanović"  # T1 first


def test_role_not_in_source_gives_no_persona_and_bad_email_is_dropped() -> None:
    src = Source(
        url="https://x.rs/tim", text="Naš tim: Jovana Ilić, koordinatorka. Pišite na info@x.rs", kind="team"
    )
    out = PeopleOut.model_validate(
        {
            "people": [
                {
                    "full_name": "Jovana Ilić",
                    "role_raw": "generalna direktorka",
                    "email": "jovana@x.rs",
                    "source_url": "https://x.rs/tim",
                    "quote": "Jovana Ilić, koordinatorka",
                }
            ]
        }  # fmt: skip
    )
    [p] = postprocess(out, [src], country="RS", pack=PACK)
    assert p.persona_key is None and p.email is None


def test_name_cleaning_rejects_non_names() -> None:
    src = Source(
        url="https://x.rs/", text="M. J. vodi radionice. Ana. Kontakt: Ana Marija Kovač 064 555 1234"
    )
    raw = [
        {"full_name": "M. J.", "role_raw": "", "email": None, "source_url": "https://x.rs/", "quote": ""},
        {"full_name": "Ana", "role_raw": "", "email": None, "source_url": "https://x.rs/", "quote": ""},
        {
            "full_name": "Ana Marija Kovač 064",
            "role_raw": "",
            "email": None,
            "source_url": "https://x.rs/",
            "quote": "",
        },
        {
            "full_name": "Ana Marija Kovač",
            "role_raw": "",
            "email": None,
            "source_url": "https://x.rs/",
            "quote": "",
        },
    ]
    people = postprocess(PeopleOut.model_validate({"people": raw}), [src], country="RS", pack=PACK)
    assert [p.full_name for p in people] == ["Ana Marija Kovač"]


def test_dedupe_merges_cyrillic_and_latin_twins() -> None:
    srcs = [
        Source(url="https://a.rs/1", text="Директор Марко Марковић", kind="team"),
        Source(url="https://a.rs/2", text="Marko Marković, marko@a.rs", kind="contact"),
    ]
    out = PeopleOut.model_validate(
        {"people": [
            {"full_name": "Марко Марковић", "role_raw": "Директор", "email": None, "source_url": "https://a.rs/1",
             "quote": "Директор Марко Марковић"},
            {"full_name": "Marko Marković", "role_raw": "", "email": "marko@a.rs", "source_url": "https://a.rs/2",
             "quote": "Marko Marković, marko@a.rs"},
        ]}
    )  # fmt: skip
    [p] = postprocess(out, srcs, country="RS", pack=PACK, lang="sr")
    assert p.full_name == "Марко Марковић" and p.role_tier == "T1" and p.email == "marko@a.rs"
    assert dedupe([p, p]) == [p]


async def _no_sleep(_: float) -> None:
    return None


async def test_extract_people_through_gateway() -> None:
    content = (FIX / "people" / "zeka_people.json").read_text()
    reply = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 900, "completion_tokens": 200, "cost": 0.0005}}  # fmt: skip
    async with httpx.AsyncClient() as client:
        ledger = InMemoryLedger()
        gw = Gateway(
            RouteTable.from_yaml(), {"openrouter": OpenRouterAdapter(client, "k")}, ledger, sleep=_no_sleep
        )
        with respx.mock() as router:
            route = router.post("https://openrouter.ai/api/v1/chat/completions").respond(200, json=reply)
            outcome = await extract_people(ORG, zeka_sources(), gateway=gw, pack=PACK)
            none = await extract_people(
                ORG, [Source(url="https://x.rs/", text="Cenovnik")], gateway=gw, pack=PACK
            )
    body = json.loads(route.calls[0].request.content)
    assert body["model"] == "google/gemini-3.1-flash-lite"  # route extract_people
    assert "Vlasnica igraonice: Milica Jovanović" in body["messages"][-1]["content"]
    assert route.call_count == 1  # the title-less org cost nothing
    assert outcome.llm_called and outcome.cost_usd == 0.0005
    assert {p.full_name for p in outcome.people} == {"Milica Jovanović", "Ana Petrović", "Stefan Ilić"}
    assert not none.llm_called and none.people == []
    assert [r.purpose for r in ledger.records] == ["extract_people"]
