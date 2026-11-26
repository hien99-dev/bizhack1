"""S0-lite compile: campaign row -> spec (ICP maps terms, lexicon, personas, rubric, discovery plan)."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest

from bizhack.compile import (
    ExtraTerms,
    area_from_text,
    build_campaign_spec,
    compile_campaign_spec,
    discovery_plan,
    matcher_from_spec,
    resolve_areas,
)
from bizhack.countries import get_pack, load_country_packs
from bizhack.gateway import Capability, Gateway, InMemoryLedger, RouteTable
from bizhack.gateway.testing import FakeAdapter

PILOT = {
    "id": str(uuid4()),
    "name": "RS pilot",
    "country": "RS",
    "icp_keys": ["play_centre", "hotel"],
    "condition_text": "runs events or activities for kids or families",
    "condition_key": "kids_family_events",
    "personas": ["owner", "head", "marketing_pr", "program_events", "playroom_manager"],
    "lead_target": 50,
    "budget_usd": 15,
    "recency_months": 12,
    "areas": ["Novi Sad", "Beograd"],
    "max_places": 100,
    "levers": {},
}


def test_pilot_spec_shape() -> None:
    spec = build_campaign_spec(PILOT)
    assert set(spec) >= {"icp_mapping", "lexicon", "rubric", "persona_map", "prior_weights", "signal_queries",
                         "feasibility", "compiled_by", "areas", "country"}  # fmt: skip
    play = spec["icp_mapping"]["play_centre"]
    assert play["maps_terms"][:2] == ["играоница", "рођендаоница"]  # main language first, both scripts
    assert {"igraonica", "rođendaonica", "játszóház"} <= set(play["maps_terms"])
    assert play["maps_search_terms"]["sr-Latn"] == ["igraonica", "rođendaonica", "dečja igraonica"]
    assert play["nace"] == ["93.29"] and play["icp_class"] == "private" and play["channel_mode"] == "ig_first"
    assert spec["icp_mapping"]["hotel"]["maps_terms"] == ["хотел", "hotel", "szálloda"]
    lex = spec["lexicon"]
    assert lex["key"] == "kids_family_events" and lex["groups"][0] == "sr_latn" and lex["term_count"] > 100
    assert all(len(v) <= 12 for v in lex["terms"].values()) and lex["terms"]["strong"]
    assert list(spec["persona_map"]) == PILOT["personas"]
    assert (
        spec["persona_map"]["owner"]["tier"] == "T1" and "vlasnik" in spec["persona_map"]["owner"]["titles"]
    )
    assert spec["persona_map"]["marketing_pr"]["tier"] == "T2"
    rubric = spec["rubric"]
    assert rubric["condition_text"] == PILOT["condition_text"] and rubric["recency_months"] == 12
    assert "within the last 12 months" in rubric["text"] and "6 months" in rubric["text"]
    plan = discovery_plan(spec)
    assert [a["key"] for a in plan["areas"]] == ["novi_sad", "beograd"] and all(
        a["known"] for a in plan["areas"]
    )
    assert plan["max_places"] == 100 and plan["language"] == "sr" and plan["max_cost_usd"] == 6.0
    assert spec["feasibility"]["est_cost_usd"]["high"] == pytest.approx(4 * 100 * 0.00018 + 4 * 0.002)
    assert spec["feasibility"]["lead_target_feasible"] is True
    json.dumps(spec)  # jsonb-ready


def test_matcher_rebuilds_from_the_stored_spec() -> None:
    spec = json.loads(json.dumps(build_campaign_spec(PILOT)))
    m = matcher_from_spec(spec)
    assert m.compiled.fingerprint == spec["lexicon"]["fingerprint"]
    assert m.match("Organizujemo dečje rođendane i kreativne radionice za decu.").band == "strong"
    assert m.match("Организујемо дечје рођендане и радионице за децу.").band == "strong"
    assert m.match("Restoran sa dečjim menijem.").band in ("none", "weak")


def test_areas_free_text_unknown_and_empty() -> None:
    rs = get_pack("RS")
    assert area_from_text(rs, "нови сад") == (rs.area("novi_sad"), True)
    area, known = area_from_text(rs, "Sremski Karlovci")
    assert not known and area.key == "sremski_karlovci" and area.en == "Sremski Karlovci"
    cyr, known = area_from_text(rs, "Бачка Паланка")
    assert (
        not known
        and cyr.key == "backa_palanka"
        and cyr.latn == "Bačka Palanka"
        and cyr.native == "Бачка Паланка"
    )
    greek, _ = area_from_text(get_pack("GR"), "Νάουσα")
    assert greek.key == "naousa" and greek.latn == "Naousa"
    spec = build_campaign_spec({**PILOT, "areas": ["Novi Sad", "Sremski Karlovci", "novi sad"]})
    assert [(a["key"], a["known"]) for a in spec["areas"]] == [
        ("novi_sad", True),
        ("sremski_karlovci", False),
    ]
    assert any("Sremski Karlovci" in w for w in spec["feasibility"]["warnings"])
    whole = build_campaign_spec({**PILOT, "areas": [], "max_places": None})
    assert whole["areas"] == [] and any("whole country" in w for w in whole["feasibility"]["warnings"])
    assert discovery_plan(whole)["max_places"] is None
    stored = resolve_areas(rs, spec["areas"])  # round trip from stored dicts, incl. ad-hoc areas
    assert [a.key for a in stored] == ["novi_sad", "sremski_karlovci"]
    assert build_campaign_spec(PILOT, areas=["beograd"])["areas"][0]["key"] == "beograd"


def test_levers_and_budget_share() -> None:
    spec = build_campaign_spec(
        {**PILOT, "max_places": None, "levers": {"max_places_total": 120, "discovery_budget_usd": 1.5}}
    )
    plan = discovery_plan(spec)
    assert plan["max_places_total"] == 120 and plan["max_cost_usd"] == 1.5
    assert spec["feasibility"]["est_max_leads"]["high"] == 120
    tight = build_campaign_spec({**PILOT, "max_places": 10, "lead_target": 80})
    assert tight["feasibility"]["lead_target_feasible"] is False
    with pytest.raises(ValueError, match="max_places"):
        build_campaign_spec({**PILOT, "max_places": 0})
    with pytest.raises(ValueError, match="icp_keys"):
        build_campaign_spec({**PILOT, "icp_keys": []})
    with pytest.raises(ValueError, match="unknown ICP"):
        build_campaign_spec({**PILOT, "icp_keys": ["spaceport"]})


def test_personas_default_and_unknown() -> None:
    spec = build_campaign_spec({**PILOT, "personas": []})
    tiers = {v["tier"] for v in spec["persona_map"].values()}
    assert tiers == {"T1", "T2"} and "staff" not in spec["persona_map"]
    odd = build_campaign_spec({**PILOT, "personas": ["owner", "astronaut"]})
    assert list(odd["persona_map"]) == ["owner"]
    assert any("astronaut" in w for w in odd["feasibility"]["warnings"])
    missing_condition = build_campaign_spec({**PILOT, "condition_key": "no_such_condition"})
    assert missing_condition["lexicon"]["key"] == "kids_family_events"
    assert any("no_such_condition" in w for w in missing_condition["feasibility"]["warnings"])


@pytest.mark.parametrize("code", sorted(load_country_packs()))
def test_every_country_compiles(code: str) -> None:
    pack = get_pack(code)
    spec = build_campaign_spec(
        {
            "country": code,
            "icp_keys": list(pack.maps_search_terms),
            "areas": [pack.areas[0].en],
            "lead_target": 5,
        }
    )
    assert set(spec["icp_mapping"]) == set(pack.maps_search_terms)
    assert all(m["maps_terms"] for m in spec["icp_mapping"].values())
    assert spec["persona_map"] and spec["lexicon"]["term_count"] > 0
    assert spec["areas"][0]["key"] == pack.areas[0].key


def test_extra_terms_are_merged_and_match() -> None:
    extra = ExtraTerms(
        strong=["žurka sa animatorima", "rođendaonica"], aud=["mališani"], act=[" ", "maskote"]
    )
    spec = build_campaign_spec(PILOT, extra_terms=extra)
    lex = spec["lexicon"]
    assert lex["extra_term_count"] >= 3 and "llm_extra" in lex["groups"]
    assert lex["fingerprint"].endswith(f"+x{lex['extra_term_count']}")
    assert matcher_from_spec(spec).match("Žurka sa animatorima subotom!").band == "strong"
    base = build_campaign_spec(PILOT)
    assert base["lexicon"]["extra_term_count"] == 0


async def test_compile_with_llm_extra_terms_through_the_gateway() -> None:
    llm = FakeAdapter("openrouter", capability=Capability.LLM, outcomes=[ExtraTerms(strong=["dečja žurka"])],
                      cost_usd=0.01)  # fmt: skip
    routes = RouteTable.from_dict(
        {"llm": {"compile": [{"adapter": "openrouter", "params": {"model": "x/y"}}]}}
    )
    ledger = InMemoryLedger()
    gw = Gateway(routes, {"openrouter": llm}, ledger)
    spec = await compile_campaign_spec(PILOT, gateway=gw, llm_extra_terms=True)
    assert "llm extra terms" in spec["compiled_by"] and spec["lexicon"]["extra_term_count"] >= 1
    assert "version" not in spec  # nothing persisted without a db
    [row] = ledger.records
    assert (row.capability, row.purpose, row.stage) == ("llm", "compile", "S0")
    prompt = llm.calls[0][0].messages[1]["content"]
    assert "runs events or activities for kids or families" in prompt
    broken = Gateway(
        routes, {"openrouter": FakeAdapter("openrouter", outcomes=[RuntimeError("boom")])}, ledger
    )
    fallback = await compile_campaign_spec(PILOT, gateway=broken, llm_extra_terms=True)
    assert fallback["lexicon"]["extra_term_count"] == 0 and "templates" in fallback["compiled_by"]
    off = await compile_campaign_spec(PILOT, gateway=gw)  # flag off by default: no LLM call
    assert len(llm.calls) == 1 and off["lexicon"]["extra_term_count"] == 0
    with pytest.raises(ValueError, match="needs db"):
        await compile_campaign_spec(uuid4())
