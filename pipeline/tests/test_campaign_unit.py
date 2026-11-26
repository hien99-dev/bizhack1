"""Pure parts of bizhack.campaign: run config, payload parsing, lead counting, status rendering,
runtime settings (no keys leak), and the RS pilot persona titles."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from bizhack.campaign import runtime
from bizhack.campaign.cli import render_status
from bizhack.campaign.commands import config_from_payload
from bizhack.campaign.repo import IN_FLIGHT, TIERS, Snapshot, terms_fingerprint
from bizhack.campaign.runner import FINAL_STATUS, STAGES, RunConfig
from bizhack.commands import CommandError
from bizhack.crawl.state import STATUSES
from bizhack.leads import LeadPick, counted_flags
from bizhack.lexicon import default_lexicon_dir, load_personas


def test_run_config_validation() -> None:
    assert RunConfig().full and RunConfig().manages_status
    sub = RunConfig(stages=["crawl", "qualify"])
    assert not sub.full and not sub.manages_status and sub.runs("crawl") and not sub.runs("people")
    assert RunConfig(stages=["crawl"], manage_status=True).manages_status
    with pytest.raises(ValueError, match="unknown stage"):
        RunConfig(stages=["crawl", "scrape"])
    with pytest.raises(ValueError):
        RunConfig(batch_size=0)
    with pytest.raises(ValueError):
        RunConfig(limit=0)
    assert STAGES[0] == "compile" and STAGES[-1] == "leads"


def test_every_stop_reason_has_a_final_status_rule() -> None:
    assert {"target_reached", "budget", "exhausted", "limit", "paused", "cancelled", "stalled"} <= set(
        FINAL_STATUS
    )
    assert FINAL_STATUS["target_reached"] == "done" and FINAL_STATUS["budget"] == "budget_blocked"
    assert FINAL_STATUS["paused"] is None and FINAL_STATUS["cancelled"] is None  # the console decided
    assert set(IN_FLIGHT) <= set(STATUSES)


def test_config_from_payload() -> None:
    cfg = config_from_payload({"limit": "20", "batch_size": 5, "social": False, "llm_extra_terms": 1})
    assert (cfg.limit, cfg.batch_size, cfg.social, cfg.llm_extra_terms) == (20, 5, False, True)
    assert config_from_payload(None).full and config_from_payload({}).limit is None
    with pytest.raises(CommandError):
        config_from_payload({"limit": "many"})
    with pytest.raises(CommandError):
        config_from_payload({"batch_size": 0})


def _pick(tier: str) -> LeadPick:
    return LeadPick(uuid4(), uuid4(), tier, "owner", 1.0)


def test_counted_flags_one_lead_per_org() -> None:
    picks = [_pick("C"), _pick("C")]
    assert counted_flags(picks, None, "org") == [True, False]
    assert counted_flags(picks, None, "person") == [True, True]
    # the best pick below min tier does not count; the next one that meets it does (org unit: one)
    assert counted_flags([_pick("D"), _pick("B2"), _pick("B1")], "B2", "org") == [False, True, False]
    assert counted_flags([_pick("D")], "C", "org") == [False]
    assert counted_flags([], None) == []


def test_terms_fingerprint_is_order_sensitive_and_stable() -> None:
    assert terms_fingerprint(["a", "b"]) == terms_fingerprint(["a", "b"]) != terms_fingerprint(["b", "a"])
    assert len(terms_fingerprint([])) == 12


def test_snapshot_derived_counts_and_render() -> None:
    snap = Snapshot(
        campaign_id=uuid4(), name="RS pilot", country="RS", status="running", lead_target=50, lead_unit="org",
        budget_usd=3.0, daily_org_cap=None, spec_version=1,
        funnel={s: 0 for s in STATUSES} | {"candidate": 10, "released": 3, "qualifying": 2, "lead_ready": 4},
        stuck=1, leads_total=6, leads_counted=4, leads_by_tier={t: 0 for t in TIERS} | {"C": 5, "B2": 1},
        spend_usd=0.75, calls=40, spend_by_stage={"S1": 0.25, "qualify": 0.5},
        calls_by_stage={"S1": 2, "qualify": 38},
        verdicts={"yes": 4, "no": 3}, persons=7, errors={"no_website": 3},
    )  # fmt: skip
    assert (snap.orgs_total, snap.candidates, snap.in_flight) == (19, 10, 4)
    assert snap.budget_left_usd == 2.25 and not snap.target_reached
    data = snap.as_dict()
    assert data["cost_per_lead_usd"] == pytest.approx(0.1875) and data["in_flight"] == 4
    text = render_status(data, {"novi_sad:play_centre": {"status": "ok", "places": 120, "cost_usd": 0.02}})
    assert "RS pilot  [running]" in text and "candidate 10, in flight 4 (stuck 1)" in text
    assert "leads: 4/50 counted (org), 6 rows; by tier: B2 1, C 5" in text
    assert "spend: $0.7500 of $3.0000 (40 calls, $0.1875/lead)" in text
    assert "S1 novi_sad:play_centre: ok, places 120" in text and "no_website 3" in text


def test_runtime_settings_read_only_the_chosen_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("OPENROUTER_API_KEY", "APIFY_TOKEN", "DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)
    env = tmp_path / ".env"
    env.write_text("OPENROUTER_API_KEY=sk-test-not-real\nAPIFY_TOKEN=\nDATABASE_URL=postgresql://u@h/db\n")
    monkeypatch.setenv(runtime.ENV_FILE_VAR, str(env))
    settings = runtime.load_settings()
    assert runtime.provider_status(settings) == {"openrouter": True, "apify": False, "reoon": False}
    assert "sk-test-not-real" not in repr(settings)  # SecretStr
    assert runtime.resolve_database_url(None, settings) == "postgresql://u@h/db"
    assert runtime.resolve_database_url("postgresql://explicit/db", settings) == "postgresql://explicit/db"
    monkeypatch.setenv("DATABASE_URL", "postgresql://env/db")
    assert runtime.resolve_database_url(None, settings) == "postgresql://env/db"
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv(runtime.ENV_FILE_VAR, "")
    assert runtime.env_file() is None
    assert runtime.provider_status(runtime.load_settings())["openrouter"] is False
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        runtime.resolve_database_url(None, runtime.load_settings())


@pytest.mark.parametrize(
    ("role", "persona", "tier"),
    [
        ("Generalni menadžer", "manager", "T1"),
        ("Menadžerka hotela", "manager", "T1"),
        ("Menadžer", "manager", "T1"),
        ("Menadžer prodaje", "sales", "T2"),
        ("Šefica prodaje", "sales", "T2"),
        ("Komercijalni direktor", "sales", "T2"),
        ("Koordinatorka animacije", "program_events", "T2"),
        ("Šef animacije", "program_events", "T2"),
        ("Event koordinator", "program_events", "T2"),
        ("Menadžerka igraonice i organizatorka rođendana", "playroom_manager", "T2"),
        ("Marketing manager", "marketing_pr", "T2"),
        ("Direktor hotela", "head", "T1"),
    ],
)
def test_rs_pilot_persona_titles(role: str, persona: str, tier: str) -> None:
    pack = load_personas(default_lexicon_dir() / "personas.yaml")
    match = pack.match_title("RS", role)
    assert match is not None and (match.persona_key, match.tier) == (persona, tier)
    assert pack.match_title("RS", "Animator") is None  # still excluded
