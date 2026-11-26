"""Seed routes.yaml, route overrides/interpolation, settings and the adapter factory."""

from __future__ import annotations

import httpx
import pytest

from bizhack.gateway import Capability, InMemoryLedger, RouteTable, Settings
from bizhack.gateway.factory import build_adapters, build_gateway, route_variables
from bizhack.gateway.routes import interpolate


def test_seed_routes_follow_plan():
    table = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/frontier"})
    qualify = table.resolve(Capability.LLM, "qualify")
    assert [e.params["model"] for e in qualify] == ["z-ai/glm-5.3-flash", "google/gemini-3.1-flash-lite"]
    glm = qualify[0].params
    assert glm["provider"]["quantizations"] == ["fp8", "bf16"]
    assert glm["provider"]["require_parameters"] is True
    assert glm["provider"]["data_collection"] == "deny"
    assert glm["provider"]["only"]
    # the GLM endpoint rejects reasoning off ("Reasoning is mandatory"): lowest effort instead
    assert glm["reasoning"] == {"effort": "low"}
    escalate = [e.params["model"] for e in table.resolve("llm", "qualify_escalate")]
    assert escalate == ["google/gemini-3.6-flash", "anthropic/claude-haiku-5.5"]
    assert [e.params["model"] for e in table.resolve("llm", "extract_people")] == [
        "google/gemini-3.1-flash-lite"
    ]
    assert table.resolve("llm", "compile")[0].params["model"] == "x/frontier"
    assert [e.adapter for e in table.resolve("serp", "anything")] == ["apify_scraperlink_serp", "serper"]
    verify = table.resolve("email_verify", "s10")
    assert [(e.adapter, e.params["price_per_1k"]) for e in verify] == [("reoon", 1.0)]
    assert [e.adapter for e in table.resolve("linkedin", "xray")] == ["linkedin_xray"]
    apify = table.resolve("linkedin", "apify")[0]
    assert (
        apify.adapter == "apify_actor"
        and apify.params["actor_id"] == "harvestapi~linkedin-profile-search-by-name"
    )


def test_compile_placeholder_falls_back(monkeypatch):
    monkeypatch.delenv("COMPILE_MODEL", raising=False)
    assert RouteTable.from_yaml().resolve("llm", "compile")[0].params["model"] == "anthropic/claude-opus-5.5"
    monkeypatch.setenv("COMPILE_MODEL", "env/model")
    assert RouteTable.from_yaml().resolve("llm", "compile")[0].params["model"] == "env/model"


def test_interpolate_rules():
    assert interpolate({"a": ["${X:-d}", 3]}, {"X": "v"}) == {"a": ["v", 3]}
    assert interpolate("p-${X:-d}-s", {}) == "p-d-s"
    with pytest.raises(ValueError):
        interpolate("${DEFINITELY_UNSET_VAR_123}")


def test_overrides_replace_chains_and_keep_others():
    table = RouteTable.from_yaml()
    override = {"llm": {"qualify": [{"adapter": "openrouter", "params": {"model": "a/b"}, "enabled": True}]}}
    patched = table.with_overrides(override)
    assert [e.key for e in patched.resolve("llm", "qualify")] == ["openrouter:a/b"]
    assert len(patched.resolve("llm", "qualify_escalate")) == 2
    assert len(table.resolve("llm", "qualify")) == 2  # original untouched
    disabled = table.with_overrides(
        {"routes": {"serp": {"default": [{"adapter": "serper", "enabled": False}]}}}
    )
    assert disabled.resolve("serp", "x") == []
    with pytest.raises(ValueError):
        RouteTable.from_dict({"not_a_capability": {"x": []}})


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    monkeypatch.setenv("APIFY_TOKEN", "ap-token")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/db")
    s = Settings(_env_file=None)
    assert s.openrouter_api_key is not None and s.openrouter_api_key.get_secret_value() == "or-key"
    assert s.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert s.database_url == "postgresql://localhost/db"
    assert s.serper_api_key is None
    assert "or-key" not in repr(s)


def test_settings_treat_empty_values_as_unset(monkeypatch):
    """A .env copied verbatim from .env.example (KEY=) must not wipe defaults or register adapters."""
    monkeypatch.setenv("OPENROUTER_BASE_URL", "")
    monkeypatch.setenv("SERPER_API_KEY", "")
    s = Settings(_env_file=None)
    assert s.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert s.serper_api_key is None


async def test_factory_registers_only_configured_adapters(monkeypatch):
    for var in ("OPENROUTER_API_KEY", "SERPER_API_KEY", "APIFY_TOKEN", "REOON_API_KEY", "COMPILE_MODEL"):
        monkeypatch.delenv(var, raising=False)
    async with httpx.AsyncClient() as client:
        assert build_adapters(Settings(_env_file=None), client) == {}
        s = Settings(_env_file=None, openrouter_api_key="k", apify_token="t", compile_model="m/x")
        adapters = build_adapters(s, client)
        assert set(adapters) == {
            "openrouter",
            "apify_actor",
            "apify_scraperlink_serp",
            "kaix_maps",
            "apify_instagram_profile",
        }
        with_reoon = build_adapters(Settings(_env_file=None, reoon_api_key="r"), client)
        assert set(with_reoon) == {"reoon"}
        assert with_reoon["reoon"].capability == Capability.EMAIL_VERIFY
        assert route_variables(s) == {"COMPILE_MODEL": "m/x"}
        gw = build_gateway(s, client, InMemoryLedger())
        assert gw.routes.resolve("llm", "compile")[0].params["model"] == "m/x"
