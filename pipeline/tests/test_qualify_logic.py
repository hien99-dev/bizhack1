"""S6/S7 pure logic: prefilter bands, evidence bundle, decision rules and the versioned prompts."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest

from bizhack.crawl import extract_page
from bizhack.crawl.fetch import decode_body
from bizhack.crawl.state import Campaign
from bizhack.gateway.adapters.openrouter import strict_json_schema
from bizhack.lexicon import compile_condition, default_lexicon_dir, load_condition, verify_quote
from bizhack.people.schema import PeopleOut
from bizhack.qualify import (
    OrgContext,
    QualifyOut,
    Source,
    build_bundle,
    campaign_matcher,
    compiled_condition,
    condition_key_for,
    events_source,
    finalize,
    load_prompt,
    parse_prompt,
    prefilter,
    qualify_sources,
    render_messages,
)

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 11, 26)
ZEKA = "https://igraonica-zeka.rs"


def campaign(**kw) -> Campaign:
    base = dict(
        id=uuid4(), name="RS pilot", country="RS", icp_keys=["play_centre", "hotel"],
        condition_text="runs events or activities for kids or families",
    )  # fmt: skip
    return Campaign.model_validate({**base, **kw})


def zeka_sources() -> list[Source]:
    out: list[Source] = []
    for name, path, kind in (
        ("home", "/", "home"),
        ("radionice", "/radionice", "events"),
        ("kontakt", "/kontakt", "contact"),
    ):
        ex = extract_page(
            (FIX / "crawl" / "zeka" / f"{name}.html").read_text(), ZEKA + path, region="RS", ref_date=TODAY
        )
        out.append(Source(url=ZEKA + path, text=ex.text, kind=kind))
        if ev := events_source(ZEKA + path, ex.events):
            out.append(ev)
    return out


def dunav_sources() -> list[Source]:
    html = decode_body((FIX / "crawl" / "dunav" / "home.html").read_bytes(), None)
    ex = extract_page(html, "https://hoteldunavskicvet.rs/", region="RS", ref_date=TODAY)
    return [Source(url=ex.url, text=ex.text, kind="home")]


ORG = OrgContext(
    org_id=uuid4(),
    name="Igraonica Zeka",
    country="RS",
    icp="play_centre",
    icp_label="Play centre",
    city="Novi Sad",
)


def out(name: str) -> QualifyOut:
    return QualifyOut.model_validate_json((FIX / "qualify" / f"{name}.json").read_text())


# --------------------------------------------------------------------------- S6


def test_campaign_condition_defaults_to_kids_family_events_with_rs_groups() -> None:
    c = campaign()
    compiled = compiled_condition(c)
    assert compiled.key == "kids_family_events"
    assert (
        list(compiled.groups)
        == load_condition(default_lexicon_dir() / "conditions" / "kids_family_events.yaml").country_groups[
            "RS"
        ]
    )
    key = condition_key_for(c, compiled)
    assert re.fullmatch(r"kids_family_events_[0-9a-f]{10}", key)
    same_text = campaign(condition_text="  Runs events or activities for KIDS or families ")
    assert condition_key_for(same_text, compiled) == key
    other_text = campaign(condition_text="runs summer camps for kids")
    assert condition_key_for(other_text, compiled) != key  # verdicts never cross condition texts
    assert condition_key_for(campaign(condition_key="kids_family_events"), compiled) == key


def test_spec_compiled_lexicon_is_used_as_is() -> None:
    cond = load_condition(default_lexicon_dir() / "conditions" / "kids_family_events.yaml")
    compiled = compile_condition(cond, groups=["intl"])
    c = campaign(spec_lexicon={"compiled": compiled.model_dump(mode="json"), "key": "kids_family_events"})
    assert compiled_condition(c).fingerprint == compiled.fingerprint
    matcher, _, _ = campaign_matcher(c)
    assert matcher.match("radionice za decu").band == "none"  # only the intl group was compiled in


def test_spec_extra_terms_become_a_campaign_group() -> None:
    text = "Petkom uveče je mini disko uz DJ-a."
    base, _, _ = campaign_matcher(campaign())
    assert base.match(text).band == "none"
    c = campaign(spec_lexicon={"condition": "kids_family_events", "extra_terms": {"strong": ["mini disko"]}})
    matcher, _, _ = campaign_matcher(c)
    assert matcher.match(text).band == "strong"


def test_play_centre_sources_are_strong_and_bundle_is_bounded() -> None:
    matcher, _, _ = campaign_matcher(campaign())
    matches = prefilter(zeka_sources(), matcher)
    assert {m.source.channel for m in matches} == {"web", "event"}
    bundle = build_bundle(ORG, matches)
    assert bundle.band == "strong"
    assert bundle.text.startswith("ORGANISATION: Igraonica Zeka | type: Play centre | city: Novi Sad")
    assert bundle.sources[0].kind == "events"  # events pages first
    assert "=== SOURCE 1: https://igraonica-zeka.rs/radionice (web, events) ===" in bundle.text
    assert bundle.token_est <= 3000
    assert len(bundle.evidence_hash) == 64
    again = build_bundle(ORG, matches)
    assert again.evidence_hash == bundle.evidence_hash
    small = build_bundle(ORG, matches, max_chars=1200)
    assert len(small.text) <= 1300 and small.evidence_hash != bundle.evidence_hash


def test_long_sources_are_cut_to_snippets_around_hits() -> None:
    matcher, _, _ = campaign_matcher(campaign())
    filler = "Ovde je opis enterijera bez ikakvih ključnih reči. " * 120
    text = filler + "Svake subote organizujemo radionice za decu." + filler
    bundle = build_bundle(ORG, prefilter([Source(url="https://x.rs/", text=text)], matcher))
    assert "radionice za decu" in bundle.text
    assert len(bundle.text) < 2000


def test_js_only_site_head_text_passes_the_prefilter() -> None:
    """A Vite/React play-centre site with an empty body still qualifies for the LLM on its
    title + meta description (live pilot: such sites used to end as no_text)."""
    matcher, _, _ = campaign_matcher(campaign())
    url = "https://tri-mala-cudovista.rs/"
    ex = extract_page((FIX / "crawl" / "spa_meta.html").read_text(), url, region="RS", ref_date=TODAY)
    bundle = build_bundle(ORG, prefilter([Source(url=url, text=ex.text, kind="home")], matcher))
    assert bundle.band == "strong"
    assert "Proslave za decu uzrasta 1-9 godina" in bundle.text
    assert verify_quote("Proslave za decu uzrasta 1-9 godina.", ex.text)[0]


def test_hotel_family_rooms_is_weak_not_strong() -> None:
    matcher, _, _ = campaign_matcher(campaign())
    matches = prefilter(dunav_sources(), matcher)
    assert build_bundle(ORG, matches).band == "weak"  # NEG 'porodične sobe' cancels; the LLM decides


async def test_band_none_routes_without_llm() -> None:
    matcher, _, _ = campaign_matcher(campaign())
    sources = [Source(url="https://x.rs/", text="Cenovnik usluga i radno vreme. Parking za goste.")]
    org = OrgContext(org_id=uuid4(), name="X", country="RS")
    no_signal = await qualify_sources(org, sources, matcher=matcher, gateway=None, condition_text="c")
    assert no_signal.route == "no_signal" and no_signal.status == "parked"
    assert no_signal.decision is not None and no_signal.decision.verdict == "no_signal"
    social_org = OrgContext(org_id=uuid4(), name="X", country="RS", has_social=True)
    social = await qualify_sources(social_org, sources, matcher=matcher, gateway=None, condition_text="c")
    assert social.route == "social" and social.status == "social_pending"
    empty = await qualify_sources(org, [], matcher=matcher, gateway=None, condition_text="c")
    assert empty.decision is not None and empty.decision.rationale == "no_text"


# --------------------------------------------------------------------------- S7 decisions


def _bundle_sources(sources: list[Source]) -> tuple[Source, ...]:
    matcher, _, _ = campaign_matcher(campaign())
    return build_bundle(ORG, prefilter(sources, matcher)).sources


def test_finalize_yes_with_verified_cross_script_quotes() -> None:
    srcs = _bundle_sources(zeka_sources())
    d = finalize(out("zeka_yes"), srcs, today=TODAY, recency_months=12)
    assert d.verdict == "yes" and d.status == "qualified"
    assert len(d.evidence) == 3 and d.dropped_quotes == 0
    assert {e.channel for e in d.evidence} == {"web", "event"}
    assert d.evidence_tier == "A"  # a dated event inside the window
    assert d.last_event_date == date(2026, 12, 27)
    assert d.audience == ("children", "families")
    assert not d.needs_escalation


def test_latin_quote_verifies_against_cyrillic_source() -> None:
    srcs = _bundle_sources(zeka_sources())
    o = out("zeka_yes").model_copy(deep=True)
    latin = "Svake subote od 11 časova u Igraonici Zeka održavamo kreativne radionice za decu"
    o.evidence[0].quote_orig = latin
    d = finalize(o, srcs, today=TODAY, recency_months=12)
    assert d.evidence[0].url == f"{ZEKA}/radionice"


def test_unverified_quote_is_dropped_and_escalates() -> None:
    d = finalize(out("zeka_bad_quote"), _bundle_sources(zeka_sources()), today=TODAY, recency_months=12)
    assert d.verdict == "yes" and len(d.evidence) == 1 and d.dropped_quotes == 1
    assert d.needs_escalation and "dropped_quotes=1" in d.notes
    assert d.evidence_tier == "B"  # undated


def test_yes_without_any_verified_quote_becomes_uncertain() -> None:
    o = out("zeka_bad_quote").model_copy(deep=True)
    o.evidence = o.evidence[:1]
    d = finalize(o, _bundle_sources(zeka_sources()), today=TODAY, recency_months=12)
    assert d.verdict == "uncertain" and d.status == "uncertain"
    assert "yes_without_verified_quote" in d.notes and d.needs_escalation


def test_stale_dated_evidence_becomes_uncertain() -> None:
    d = finalize(out("zeka_yes"), _bundle_sources(zeka_sources()), today=date(2028, 6, 1), recency_months=6)
    assert d.verdict == "uncertain" and "evidence_outside_recency_window" in d.notes


def test_mid_confidence_escalates_and_confidence_is_clamped() -> None:
    srcs = _bundle_sources(zeka_sources())
    assert finalize(out("zeka_mid"), srcs, today=TODAY, recency_months=12).needs_escalation
    o = out("zeka_yes").model_copy(update={"confidence": 7.0})
    assert finalize(o, srcs, today=TODAY, recency_months=12).confidence == 1.0


def test_hotel_no_keeps_its_evidence() -> None:
    d = finalize(out("dunav_no"), _bundle_sources(dunav_sources()), today=TODAY, recency_months=12)
    assert d.verdict == "no" and d.status == "rejected" and len(d.evidence) == 2
    assert not d.needs_escalation


def test_quote_for_wrong_url_still_verifies_against_another_source() -> None:
    o = out("zeka_mid").model_copy(deep=True)
    o.evidence[0].source_url = "https://elsewhere.rs/"
    d = finalize(o, _bundle_sources(zeka_sources()), today=TODAY, recency_months=12)
    assert d.evidence[0].url == f"{ZEKA}/"


# --------------------------------------------------------------------------- prompts


def test_qualify_prompt_structure_and_rendering() -> None:
    t = load_prompt("qualify_v1")
    assert t.version == "qualify_v1"
    assert [r for r, _ in t.messages] == [
        "system",
        "user",
        "assistant",
        "user",
        "assistant",
        "user",
        "assistant",
        "user",
    ]
    assert t.slots == {"condition", "icp", "today", "recency_months", "window_start", "bundle"}
    matcher, _, _ = campaign_matcher(campaign())
    bundle = build_bundle(ORG, prefilter(zeka_sources(), matcher))
    msgs = render_messages(t, bundle, condition_text="runs events for kids", icp="Play centre", today=TODAY,
                           recency_months=12)  # fmt: skip
    assert "CONDITION: runs events for kids" in msgs[0]["content"]
    assert "events on or after 2025-11-25 are recent" in msgs[0]["content"]
    assert msgs[-1]["content"] == bundle.text
    assert not any("{{" in m["content"] for m in msgs)


@pytest.mark.parametrize("name", ["qualify_v1", "qualify_v2", "people_v1"])
def test_few_shot_answers_match_schema_and_quote_their_examples(name: str) -> None:
    t = load_prompt(name)
    pairs = [(t.messages[i][1], t.messages[i + 1][1]) for i in range(1, len(t.messages) - 1, 2)]
    assert pairs
    for user, assistant in pairs:
        if name.startswith("qualify"):
            answer = QualifyOut.model_validate(json.loads(assistant))
            quotes = [e.quote_orig for e in answer.evidence]
            urls = {e.source_url for e in answer.evidence}
        else:
            people = PeopleOut.model_validate(json.loads(assistant))
            quotes = [p.quote for p in people.people] + [p.full_name for p in people.people]
            urls = {p.source_url for p in people.people}
        assert all(u in user for u in urls)
        for q in quotes:
            assert verify_quote(q, user)[0], q


def test_negative_few_shot_is_a_hotel_family_rooms_no() -> None:
    t = load_prompt("qualify_v1")
    answers = [QualifyOut.model_validate(json.loads(txt)) for role, txt in t.messages if role == "assistant"]
    assert [a.verdict for a in answers] == ["yes", "yes", "no"]
    assert any(re.search(r"[Ѐ-ӿ]", txt) for role, txt in t.messages if role == "user")  # a Cyrillic shot


def test_prompt_parse_errors() -> None:
    with pytest.raises(ValueError, match="role:system"):
        parse_prompt("<!-- role:user -->\nhi", "x")
    with pytest.raises(ValueError, match="no <!-- role"):
        parse_prompt("just text", "x")
    t = parse_prompt("<!-- role:system -->\nA {{a}}\n<!-- role:user -->\n{{b}}", "x")
    with pytest.raises(KeyError, match="missing"):
        t.render(a=1)
    with pytest.raises(KeyError, match="unknown"):
        t.render(a=1, b=2, c=3)
    assert t.render(a="{{b}}", b="x")[0]["content"] == "A {{b}}"  # values are never re-expanded


def test_output_schema_is_strict() -> None:
    schema = strict_json_schema(QualifyOut.model_json_schema())
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(QualifyOut.model_fields)
    item = schema["properties"]["evidence"]["items"]
    assert item["additionalProperties"] is False and "event_date" in item["required"]
    assert schema["properties"]["verdict"]["enum"] == ["yes", "no", "uncertain", "no_signal"]


def test_qualify_v2_is_the_stage_prompt_and_rejects_generic_celebrations() -> None:
    """Live RS smoke QA: a hotel restaurant 'for weddings, birthdays and other celebrations' was a
    false YES under v1. v2 adds rule 5 and a fourth few-shot (same venue-hire pattern -> no)."""
    from bizhack.qualify.stage import PROMPT_NAME

    assert PROMPT_NAME == "qualify_v2"
    t = load_prompt(PROMPT_NAME)
    assert t.version == "qualify_v2"
    assert [r for r, _ in t.messages] == ["system"] + ["user", "assistant"] * 4 + ["user"]
    assert t.slots == {"condition", "icp", "today", "recency_months", "window_start", "bundle"}
    system = t.messages[0][1]
    assert "Generic celebrations and venue hire" in system and "gaming room" in system
    answers = [QualifyOut.model_validate(json.loads(txt)) for role, txt in t.messages if role == "assistant"]
    assert [a.verdict for a in answers] == ["yes", "yes", "no", "no"]
    assert "svadbe, rođendane" in answers[-1].evidence[0].quote_orig
