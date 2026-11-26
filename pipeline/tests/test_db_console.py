"""Console contract (db/migrations/20261126000006_console.sql): campaign columns, command, app_settings,
blob, ledger indexes and the column lists + numbers of v_campaign_summary / v_lead_list / v_org_list.

The column lists below are the web <-> pipeline contract: change them together with web/lib.
"""

from __future__ import annotations

from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.types.json import Jsonb

pytestmark = pytest.mark.db

V_CAMPAIGN_SUMMARY = [
    "id",
    "name",
    "country",
    "icp_keys",
    "condition_text",
    "condition_key",
    "personas",
    "persona_pack_id",
    "lead_target",
    "lead_unit",
    "min_contact_tier",
    "budget_usd",
    "max_cpl_usd",
    "daily_org_cap",
    "recency_months",
    "linkedin_mode",
    "levers",
    "max_people_per_org",
    "areas",
    "max_places",
    "duplicated_from",
    "deadline",
    "status",
    "current_spec_version",
    "created_by",
    "approved_by",
    "approved_at",
    "created_at",
    "updated_at",
    "orgs_total",
    "orgs_candidate",
    "orgs_released",
    "orgs_in_flight",
    "orgs_qualified",
    "orgs_rejected",
    "orgs_uncertain",
    "orgs_failed",
    "orgs_lead_ready",
    "leads_total",
    "leads_ready",
    "leads_counted",
    "leads_freemail",
    "leads_by_tier",
    "spend_usd",
    "calls_total",
    "cost_per_lead_usd",
    "progress",
    "budget_used",
    "budget_remaining_usd",
    "commands_pending",
    "last_command_kind",
    "last_command_status",
    "last_call_at",
    "last_activity_at",
]
V_LEAD_LIST = [
    "lead_id",
    "campaign_id",
    "campaign_name",
    "org_id",
    "person_id",
    "best_contact_id",
    "tier",
    "persona_key",
    "score",
    "counted",
    "count_reason",
    "qa_status",
    "qa_reason",
    "lead_status",
    "exported_at",
    "created_at",
    "updated_at",
    "org_name",
    "org_name_latn",
    "org_script",
    "country",
    "icp_class",
    "icp_types",
    "municipality",
    "city",
    "website_url",
    "website_domain",
    "person_name",
    "person_name_latn",
    "person_role_raw",
    "person_role",
    "person_role_tier",
    "person_linkedin_url",
    "person_source_url",
    "person_last_confirmed",
    "contact_channel",
    "contact_value",
    "email_class",
    "is_freemail",
    "contact_verify_status",
    "contact_provenance",
    "contact_source_url",
    "email",
    "phone",
    "verdict_id",
    "verdict",
    "evidence_tier",
    "confidence",
    "last_event_date",
    "evidence_count",
    "evidence_quote",
    "evidence_quote_en",
    "evidence_url",
    "evidence_channel",
    "evidence_date",
    "evidence_verified",
]
V_ORG_LIST = [
    "org_id",
    "name_orig",
    "name_latn",
    "script",
    "country",
    "org_kind",
    "parent_org_id",
    "icp_class",
    "icp_types",
    "legal_form",
    "municipality",
    "city",
    "address",
    "lat",
    "lng",
    "website_url",
    "website_domain",
    "site_key",
    "has_own_domain",
    "phones_e164",
    "lifecycle",
    "first_seen",
    "refreshed_at",
    "campaign_org_id",
    "campaign_id",
    "campaign_name",
    "status",
    "p_qual",
    "p_contact",
    "est_cost_usd",
    "priority",
    "wave_no",
    "prefilter_band",
    "verdict_id",
    "verdict",
    "confidence",
    "evidence_tier",
    "last_event_date",
    "cost_usd",
    "attempts",
    "last_error_class",
    "released_at",
    "membership_created_at",
    "membership_updated_at",
    "is_latest_membership",
    "evidence_count",
    "latest_verdict",
    "latest_verdict_at",
    "n_campaigns",
    "n_leads",
    "best_tier",
    "socials",
    "identifiers",
    "source_kinds",
    "source_adapters",
    "n_persons",
    "updated_at",
]

Conn = psycopg.Connection[Any]


def _val(conn: Conn, sql: str, params: Any = None) -> Any:
    row = conn.execute(sql, params).fetchone()
    assert row is not None
    return row[0]


def _columns(conn: Conn, rel: str) -> list[str]:
    rows = conn.execute(
        "select column_name from information_schema.columns "
        "where table_schema = 'public' and table_name = %s "
        "order by ordinal_position",
        (rel,),
    ).fetchall()
    return [r[0] for r in rows]


@pytest.mark.parametrize(
    ("view", "expected"),
    [("v_campaign_summary", V_CAMPAIGN_SUMMARY), ("v_lead_list", V_LEAD_LIST), ("v_org_list", V_ORG_LIST)],
)
def test_view_column_contract(pg_conn: Conn, view: str, expected: list[str]) -> None:
    assert _columns(pg_conn, view) == expected


def test_campaign_console_columns(pg_conn: Conn) -> None:
    cid = _val(
        pg_conn,
        "insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd) "
        "values ('c', 'RS', '{play_centre,hotel}', 'kids', 10, 5) returning id",
    )
    row = pg_conn.execute(
        "select max_people_per_org, areas, max_places, duplicated_from from campaign where id = %s", (cid,)
    ).fetchone()
    assert row == (2, [], None, None)
    pg_conn.execute(
        "update campaign set areas = '{Novi Sad,Beograd}', max_places = 300, max_people_per_org = 3 "
        "where id = %s",
        (cid,),
    )
    copy = _val(
        pg_conn,
        "insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd, "
        "duplicated_from) "
        "values ('copy', 'RS', '{hotel}', 'kids', 10, 5, %s) returning id",
        (cid,),
    )
    assert _val(pg_conn, "select duplicated_from from campaign where id = %s", (copy,)) == cid
    for sql in (
        "update campaign set max_people_per_org = 4",
        "update campaign set max_people_per_org = 0",
        "update campaign set max_places = 0",
    ):
        with pytest.raises(errors.CheckViolation), pg_conn.transaction():
            pg_conn.execute(sql)


def test_app_settings_singleton(pg_conn: Conn) -> None:
    row = pg_conn.execute(
        "select workspace_name, monthly_budget_usd, default_campaign_budget_usd, budget_alert_threshold, "
        "default_country, default_recency_months, default_linkedin_mode, qa_sample_rate, qa_min_precision "
        "from app_settings"
    ).fetchall()
    assert [tuple(map(str, r)) for r in row] == [
        ("BizHack", "400.00", "50.00", "0.800", "RS", "12", "xray", "0.050", "0.900")
    ]
    with pytest.raises(errors.CheckViolation), pg_conn.transaction():
        pg_conn.execute("insert into app_settings (id) values (false)")
    with pytest.raises(errors.UniqueViolation), pg_conn.transaction():
        pg_conn.execute("insert into app_settings (id) values (true)")
    with pytest.raises(errors.CheckViolation), pg_conn.transaction():
        pg_conn.execute("update app_settings set qa_sample_rate = 1.5")
    before = _val(pg_conn, "select updated_at from app_settings")
    pg_conn.commit()
    try:
        pg_conn.execute("update app_settings set workspace_name = 'Acme'")
        assert _val(pg_conn, "select updated_at from app_settings") > before
    finally:
        pg_conn.rollback()


def test_blob_table_and_ledger_indexes(pg_conn: Conn) -> None:
    pg_conn.execute(
        "insert into blob (key, content, size_bytes, sha256) values ('k', '\\x00', 1, %s)", ("a" * 64,)
    )
    for bad in (
        "insert into blob (key, content, size_bytes, sha256) values ('', '\\x00', 1, repeat('a', 64))",
        "insert into blob (key, content, size_bytes, sha256) values ('k2', '\\x00', 1, 'nothex')",
    ):
        with pytest.raises(errors.CheckViolation), pg_conn.transaction():
            pg_conn.execute(bad)
    defs = dict(
        pg_conn.execute(
            "select indexname, indexdef from pg_indexes where tablename = 'provider_call'"
        ).fetchall()
    )
    assert "(campaign_id, ts DESC)" in defs["provider_call_campaign_ts_idx"]
    assert "(ts DESC)" in defs["provider_call_ts_desc_idx"]
    assert "provider_call_ts_idx" not in defs and "provider_call_campaign_idx" not in defs


def test_provider_route_key_allows_one_adapter_per_actor(pg_conn: Conn) -> None:
    sql = (
        "insert into provider_route (capability, purpose, rank, provider, adapter, params) "
        "values ('discovery', 'maps', %s, 'apify', 'apify_actor', %s) returning route_key"
    )
    assert _val(pg_conn, sql, (0, Jsonb({"actor_id": "a~x"}))) == "apify_actor:a~x"
    assert _val(pg_conn, sql, (1, Jsonb({"actor_id": "b~y"}))) == "apify_actor:b~y"
    with pytest.raises(errors.UniqueViolation), pg_conn.transaction():
        pg_conn.execute(sql, (2, Jsonb({"actor_id": "a~x"})))


# ---------------------------------------------------------------------------------------------- view numbers


def _fixture(conn: Conn) -> dict[str, Any]:
    """Two campaigns, three orgs (one in both, one in none), leads across tiers, ledger + commands."""
    ids: dict[str, Any] = {}
    conn.execute(
        "insert into condition (condition_key, text) values ('kfe_t', 'kids') on conflict do nothing"
    )
    for name, budget, target in (("A", 10, 4), ("B", 0, 1)):
        ids[name] = _val(
            conn,
            "insert into campaign (name, country, icp_keys, condition_text, condition_key, lead_target, "
            "budget_usd, status, areas) "
            "values (%s, 'RS', '{play_centre}', 'kids', 'kfe_t', %s, %s, 'running', '{Novi Sad}') "
            "returning id",
            (name, target, budget),
        )
    for key, name in (("o1", "Играоница Зека"), ("o2", "Hotel Dunav"), ("o3", "Nowhere Org")):
        ids[key] = _val(
            conn,
            "insert into org (country, name_orig, script, icp_types, geom, phones_e164, website_url) "
            "values ('RS', %s, %s, '{play_centre}', 'SRID=4326;POINT(19.83 45.26)', '{+381215550101}', "
            "'https://zeka.example') returning id",
            (name, "Cyrl" if key == "o1" else "Latn"),
        )
    conn.execute(
        "insert into org_identifier (org_id, scheme, value) values (%s, 'PLACE_ID', 'ChIJx'), "
        "(%s, 'GMAPS_CID', '123')",
        (ids["o1"], ids["o1"]),
    )
    conn.execute(
        "insert into social_profile (org_id, platform, handle, url) values "
        "(%s, 'instagram', 'zeka', 'https://instagram.com/zeka'), (%s, 'facebook', 'zeka.fb', null)",
        (ids["o1"], ids["o1"]),
    )
    for kind, adapter in (("maps", "kaix"), ("web", "crawler"), ("maps", "kaix")):
        conn.execute(
            "insert into source_record (adapter, adapter_version, source_key, payload_hash, org_id, kind) "
            "values (%s, '1', %s, md5(random()::text), %s, %s)",
            (adapter, f"{adapter}-{kind}", ids["o1"], kind),
        )
    ids["v1"] = _val(
        conn,
        "insert into verdict (org_id, condition_key, evidence_hash, prompt_version, verdict) "
        "values (%s, 'kfe_t', 'e1', 'p1', 'yes') returning id",
        (ids["o1"],),
    )
    conn.execute(
        "insert into evidence (verdict_id, channel, url, quote_orig, verified, rank) values "
        "(%s, 'web', 'https://zeka.example/a', 'Радионица за децу', true, 1), "
        "(%s, 'web', 'https://zeka.example/b', 'Rođendani svake subote', true, 0), "
        "(%s, 'ig', 'https://instagram.com/p/1', 'unverified', false, 0)",
        (ids["v1"], ids["v1"], ids["v1"]),
    )
    conn.execute(
        "insert into campaign_org (campaign_id, org_id, status, verdict_id, updated_at) values "
        "(%s, %s, 'lead_ready', %s, now() - interval '2 days'), "
        "(%s, %s, 'rejected', null, now() - interval '1 day'), "
        "(%s, %s, 'candidate', null, now())",
        (ids["A"], ids["o1"], ids["v1"], ids["A"], ids["o2"], ids["B"], ids["o1"]),
    )
    persons = {}
    for n in ("Милица Зекић", "Ana Lazić"):
        persons[n] = _val(
            conn,
            "insert into person (org_id, full_name, name_key, source_type, role_tier) "
            "values (%s, %s, %s, 'org_site', 'T1') returning id",
            (ids["o1"], n, n.lower()),
        )
    ids["p1"], ids["p2"] = persons.values()
    cp = {}
    for key, person, channel, value, eclass, tier in (
        ("e1", ids["p1"], "email", "milica@zeka.example", "personal_work", "A1"),
        ("ph1", ids["p1"], "phone", "+381215550999", None, "C"),
        ("e2", ids["p2"], "email", "ana.zeka@gmail.com", "org_freemail", "B2"),
        ("eorg", None, "email", "info@zeka.example", "role", "D"),
    ):
        cp[key] = _val(
            conn,
            "insert into contact_point (org_id, person_id, channel, value, value_norm, email_class, "
            "provenance, tier) values (%s, %s, %s, %s, %s, %s, 'org_published', %s) returning id",
            (ids["o1"], person, channel, value, value, eclass, tier),
        )
    ids["l1"] = _val(
        conn,
        "insert into lead (campaign_id, org_id, person_id, best_contact_id, tier, counted) "
        "values (%s, %s, %s, %s, 'A1', true) returning id",
        (ids["A"], ids["o1"], ids["p1"], cp["e1"]),
    )
    ids["l2"] = _val(
        conn,
        "insert into lead (campaign_id, org_id, person_id, best_contact_id, tier, counted) "
        "values (%s, %s, %s, %s, 'B2', false) returning id",
        (ids["A"], ids["o1"], ids["p2"], cp["e2"]),
    )
    ids["l3"] = _val(
        conn,
        "insert into lead (campaign_id, org_id, person_id, best_contact_id, tier, status) "
        "values (%s, %s, null, %s, 'D', 'suppressed') returning id",
        (ids["A"], ids["o2"], None),
    )
    for est, actual in ((0.5, 0.4), (0.25, None), (1.0, 0.0)):
        conn.execute(
            "insert into provider_call (provider, adapter, adapter_version, capability, purpose, "
            "campaign_id, "
            "unit_type, est_usd, actual_usd, request_hash, status) "
            "values ('apify', 'kaix_maps', '1', 'discovery', 'maps', %s, 'items', %s, %s, 'h', 'ok')",
            (ids["A"], est, actual),
        )
    conn.execute("insert into command (kind, campaign_id) values ('campaign.release', %s)", (ids["A"],))
    return ids


def test_campaign_summary_numbers(pg_conn: Conn) -> None:
    ids = _fixture(pg_conn)
    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        a = cur.execute("select * from v_campaign_summary where id = %s", (ids["A"],)).fetchone()
        b = cur.execute("select * from v_campaign_summary where id = %s", (ids["B"],)).fetchone()
    assert a is not None and b is not None
    assert (
        a["orgs_total"],
        a["orgs_released"],
        a["orgs_qualified"],
        a["orgs_rejected"],
        a["orgs_lead_ready"],
    ) == (2, 2, 1, 1, 1)
    assert (a["leads_total"], a["leads_ready"], a["leads_counted"], a["leads_freemail"]) == (2, 2, 1, 1)
    assert a["leads_by_tier"] == {"A1": 1, "A2": 0, "B1": 0, "B2": 1, "C": 0, "D": 0}  # suppressed D excluded
    assert float(a["spend_usd"]) == pytest.approx(0.65)  # 0.4 + 0.25 (estimate) + 0.0
    assert float(a["cost_per_lead_usd"]) == pytest.approx(0.65)
    assert a["progress"] == pytest.approx(0.25) and a["budget_used"] == pytest.approx(0.065)
    assert float(a["budget_remaining_usd"]) == pytest.approx(9.35)
    assert (a["calls_total"], a["commands_pending"], a["last_command_kind"], a["last_command_status"]) == (
        3,
        1,
        "campaign.release",
        "pending",
    )
    assert a["areas"] == ["Novi Sad"] and a["last_activity_at"] >= a["last_call_at"]
    # Empty campaign: zeros, not nulls; zero budget never divides by zero.
    assert (b["orgs_total"], b["orgs_candidate"], b["leads_total"], float(b["spend_usd"])) == (1, 1, 0, 0.0)
    assert b["cost_per_lead_usd"] is None and b["budget_used"] == 0 and b["leads_by_tier"]["A1"] == 0


def test_lead_list_rows(pg_conn: Conn) -> None:
    ids = _fixture(pg_conn)
    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        rows = {
            r["lead_id"]: r
            for r in cur.execute("select * from v_lead_list where campaign_id = %s", (ids["A"],))
        }
    assert set(rows) == {ids["l1"], ids["l2"], ids["l3"]}  # suppressed included (lead_status filter)
    l1, l2, l3 = rows[ids["l1"]], rows[ids["l2"]], rows[ids["l3"]]
    assert (l1["campaign_name"], l1["org_name"], l1["org_script"], l1["person_name"]) == (
        "A",
        "Играоница Зека",
        "Cyrl",
        "Милица Зекић",
    )
    assert (l1["email"], l1["phone"], l1["is_freemail"], l1["icp_types"]) == (
        "milica@zeka.example",
        "+381215550999",
        False,
        ["play_centre"],
    )
    assert (l1["verdict"], l1["evidence_count"], l1["evidence_quote"], l1["evidence_verified"]) == (
        "yes",
        3,
        "Rođendani svake subote",
        True,
    )  # verified first, then rank
    assert (l2["tier"], l2["is_freemail"], l2["email"], l2["phone"]) == (
        "B2",
        True,
        "ana.zeka@gmail.com",
        "+381215550101",
    )
    assert (l3["lead_status"], l3["verdict"], l3["evidence_count"], l3["email"], l3["phone"]) == (
        "suppressed",
        None,
        0,
        None,
        "+381215550101",
    )


def test_org_list_rows(pg_conn: Conn) -> None:
    ids = _fixture(pg_conn)
    with pg_conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        rows = cur.execute(
            "select * from v_org_list where org_id = any(%s)", ([ids["o1"], ids["o2"], ids["o3"]],)
        ).fetchall()
    by = {(r["org_id"], r["campaign_id"]): r for r in rows}
    assert len(rows) == 4  # o1 x 2 memberships, o2 x 1, o3 without membership
    o1a, o1b = by[(ids["o1"], ids["A"])], by[(ids["o1"], ids["B"])]
    assert o1b["is_latest_membership"] and not o1a["is_latest_membership"]
    assert (o1a["status"], o1a["verdict"], o1a["evidence_count"], o1a["n_leads"], o1a["best_tier"]) == (
        "lead_ready",
        "yes",
        3,
        2,
        "A1",
    )
    assert (o1b["status"], o1b["verdict"], o1b["evidence_count"], o1b["n_leads"], o1b["best_tier"]) == (
        "candidate",
        None,
        0,
        0,
        None,
    )
    assert o1a["n_campaigns"] == 2 and o1a["latest_verdict"] == "yes" and o1a["n_persons"] == 2
    assert o1a["socials"] == [
        {"platform": "facebook", "handle": "zeka.fb", "url": None},
        {"platform": "instagram", "handle": "zeka", "url": "https://instagram.com/zeka"},
    ]
    assert o1a["identifiers"] == [
        {"scheme": "GMAPS_CID", "value": "123"},
        {"scheme": "PLACE_ID", "value": "ChIJx"},
    ]
    assert sorted(o1a["source_kinds"]) == ["maps", "web"] and sorted(o1a["source_adapters"]) == [
        "crawler",
        "kaix",
    ]
    assert o1a["lat"] == pytest.approx(45.26) and o1a["lng"] == pytest.approx(19.83)
    o2 = by[(ids["o2"], ids["A"])]
    assert (o2["status"], o2["n_leads"], o2["best_tier"], o2["socials"], o2["identifiers"]) == (
        "rejected",
        0,
        None,
        [],
        [],
    )  # suppressed lead does not count
    o3 = by[(ids["o3"], None)]
    assert o3["is_latest_membership"] and o3["campaign_org_id"] is None and o3["n_campaigns"] == 0
    assert o3["source_kinds"] == [] and o3["lifecycle"] == "active"
