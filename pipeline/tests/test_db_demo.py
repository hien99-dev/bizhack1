"""bizhack db seed-demo: deterministic fictional dataset that satisfies every constraint."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest

from bizhack.db import demo

ANCHOR = datetime(2026, 11, 26, 12, tzinfo=UTC)


def test_dataset_shape() -> None:
    counts = demo.demo_summary()
    assert counts["campaign"] == 3 and counts["org"] == 60
    assert counts["lead"] == 26 and counts["provider_call"] == 200
    assert counts["person"] >= 20 and counts["verdict"] >= 40


def test_build_is_deterministic() -> None:
    a, b = demo.build(ANCHOR), demo.build(ANCHOR)
    assert a.tables.keys() == b.tables.keys()
    for table in ("org", "lead", "provider_call", "contact_point"):
        assert [r["id"] for r in a.tables[table]] == [r["id"] for r in b.tables[table]]
    assert [r["est_usd"] for r in a.tables["provider_call"]] == [
        r["est_usd"] for r in b.tables["provider_call"]
    ]


def test_dataset_is_fictional_and_mixed() -> None:
    rows = demo.build(ANCHOR).tables
    assert all(r["website_domain"] is None or r["website_domain"].endswith(".example") for r in rows["org"])
    emails = [r["value"] for r in rows["contact_point"] if r["channel"] == "email"]
    assert all(e.split("@")[1].endswith(".example") or ".demo@" in e for e in emails)
    assert {r["script"] for r in rows["org"]} >= {"Latn", "Cyrl", "Grek"}
    assert {r["country"] for r in rows["org"]} == {"RS", "HR", "GR"}
    tiers = [r["tier"] for r in rows["lead"]]
    assert {"A1", "B1", "B2", "C", "D"} <= set(tiers)
    calls = rows["provider_call"]
    assert min(c["ts"] for c in calls) >= ANCHOR - timedelta(days=14)
    assert {c["status"] for c in calls} >= {"ok", "error"} and any(c["cache_hit"] for c in calls)


@pytest.mark.db
def test_seed_reset_and_views(pg_fresh_db: Any) -> None:
    url = pg_fresh_db()
    with psycopg.connect(url) as conn:
        # Real rows must survive --reset.
        conn.execute(
            "insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd) "
            "values ('real', 'RS', '{hotel}', 'c', 1, 1)"
        )
        conn.execute("insert into org (country, name_orig) values ('RS', 'Real Org')")
        conn.commit()
        counts = demo.seed_demo(conn)
        assert counts["lead"] == 26 and counts["org"] == 60
        with pytest.raises(demo.DemoAlreadyLoaded):
            demo.seed_demo(conn)
        assert demo.seed_demo(conn, reset=True) == counts

        def q(sql: str) -> Any:
            return conn.execute(sql).fetchall()

        assert q("select count(*) from campaign") == [(4,)]
        assert q("select count(*) from org") == [(61,)]
        summary = q(
            "select country, status, orgs_total, leads_total, leads_counted, spend_usd > 0, calls_total "
            "from v_campaign_summary where created_by is not null order by country"
        )
        assert [r[:2] for r in summary] == [("GR", "paused"), ("HR", "done"), ("RS", "running")]
        assert [r[2] for r in summary] == [16, 16, 28] and sum(r[3] for r in summary) == 26
        assert all(r[5] for r in summary) and sum(r[6] for r in summary) == 200
        assert q("select count(*) from v_lead_list where is_freemail") == [(6,)]  # 5 B2 + 1 D (no website)
        assert q("select count(*) from v_org_list where is_latest_membership") == [(61,)]
        assert q("select count(*) from blob where key like 'demo/%'") == [(86,)]
        assert q("select bool_and(storage_key in (select key from blob)) from page") == [(True,)]

        demo.delete_demo(conn)
        conn.commit()
        assert q("select name from campaign") == [("real",)]
        assert q("select name_orig from org") == [("Real Org",)]
        for table in ("provider_call", "blob", "social_profile", "source_record", "domain_fact", "lead"):
            assert q(f"select count(*) from {table}") == [(0,)], table
