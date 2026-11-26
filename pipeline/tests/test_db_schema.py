"""Schema tests on the migrated schema with the Supabase roles present (``pg_url_supabase``).

The database comes from tests/conftest.py (one throwaway PostGIS container per session, migrated
with bizhack.db.migrate). Needs Docker; skips cleanly without it.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import psycopg
import pytest
from psycopg import errors
from psycopg.types.json import Jsonb

pytestmark = pytest.mark.db

CORE_TABLES = {
    "org", "org_identifier", "source_record", "org_text", "page", "page_signal", "event_signal",
    "social_profile", "social_post", "contact_point", "domain_fact", "person", "icp", "condition",
    "persona_pack", "campaign", "campaign_spec", "campaign_org", "verdict", "evidence", "lead",
    "manual_task", "suppression", "provider_call", "provider_route", "model_route", "llm_cache",
    "serp_cache", "eval_set", "eval_item", "eval_run",
}  # fmt: skip
PARKED_COMPLIANCE_TABLES = {
    "jurisdiction_policy", "lia_record", "notice_template", "dsar_request", "export_audit",
    "registry_person_staging",
}  # fmt: skip
PROCRASTINATE_TABLES = {
    "procrastinate_jobs", "procrastinate_events", "procrastinate_periodic_defers", "procrastinate_workers",
}  # fmt: skip
AUTHENTICATED_READABLE = {
    "campaign", "campaign_spec", "campaign_org", "org", "verdict", "evidence", "person", "contact_point",
    "lead", "manual_task",
}  # fmt: skip

# Shared contract with the gateway's ledger record model: (name, type, nullable), in order.
PROVIDER_CALL_COLUMNS = [
    ("id", "uuid", "NO"),
    ("ts", "timestamp with time zone", "NO"),
    ("provider", "text", "NO"),
    ("adapter", "text", "NO"),
    ("adapter_version", "text", "NO"),
    ("capability", "text", "NO"),
    ("purpose", "text", "NO"),
    ("campaign_id", "uuid", "YES"),
    ("org_id", "uuid", "YES"),
    ("stage", "text", "YES"),
    ("units", "numeric", "NO"),
    ("unit_type", "text", "NO"),
    ("est_usd", "numeric", "NO"),
    ("actual_usd", "numeric", "YES"),
    ("request_hash", "text", "NO"),
    ("cache_hit", "boolean", "NO"),
    ("status", "text", "NO"),
    ("error_class", "text", "YES"),
    ("latency_ms", "integer", "NO"),
    ("external_run_id", "text", "YES"),
]


@dataclass(frozen=True)
class PgEnv:
    url: str
    has_postgis: bool


@pytest.fixture(scope="module")
def pg(pg_url_supabase: str) -> PgEnv:
    """The migrated schema with the Supabase roles present (conftest: one container per session)."""
    return PgEnv(url=pg_url_supabase, has_postgis=True)


@pytest.fixture
def db(pg: PgEnv) -> Iterator[psycopg.Connection[Any]]:
    """A connection whose work is rolled back after the test."""
    with psycopg.connect(pg.url) as conn:
        yield conn
        conn.rollback()


def _val(conn: psycopg.Connection[Any], sql: str, params: Any = None) -> Any:
    row = conn.execute(sql, params).fetchone()
    assert row is not None
    return row[0]


def _unique_keys(conn: psycopg.Connection[Any], table: str) -> set[tuple[str, ...]]:
    rows = conn.execute(
        """
        select array_agg(a.attname::text order by k.ord)
        from pg_constraint c
        cross join lateral unnest(c.conkey) with ordinality as k(attnum, ord)
        join pg_attribute a on a.attrelid = c.conrelid and a.attnum = k.attnum
        where c.conrelid = %s::regclass and c.contype = 'u'
        group by c.oid
        """,
        (table,),
    ).fetchall()
    return {tuple(r[0]) for r in rows}


def _seed(conn: psycopg.Connection[Any], has_postgis: bool) -> dict[str, Any]:
    """Insert one org through to a lead; returns the ids."""
    ids: dict[str, Any] = {}
    ids["org"] = _val(
        conn,
        """
        insert into org (country, icp_class, icp_types, name_orig, script, name_latn, key_ascii_dj,
                         key_ascii_d, city, geom, website_url, website_domain, site_key, has_own_domain)
        values ('RS', 'public', '{museum}', 'Музеј града Београда', 'Cyrl', 'Muzej grada Beograda',
                'muzej grada beograda', 'muzej grada beograda', 'Beograd', %s,
                'https://mgb.org.rs', 'mgb.org.rs', 'mgb.org.rs', true)
        returning id
        """,
        ("SRID=4326;POINT(20.4573 44.8176)" if has_postgis else None,),
    )
    conn.execute(
        "insert into org_identifier (org_id, scheme, value) values (%s, 'RS_MB', '07023014')", (ids["org"],)
    )
    conn.execute(
        "insert into condition (condition_key, text) "
        "values ('kids_events_v1', 'runs events for kids or families')"
    )
    ids["campaign"] = _val(
        conn,
        """
        insert into campaign (name, country, icp_keys, condition_text, condition_key, personas,
                              lead_target, budget_usd, recency_months, linkedin_mode, levers, status)
        values ('RS museums pilot', 'RS', '{museum}', 'runs events for kids or families', 'kids_events_v1',
                '["director", "museum_educator"]', 150, 50, 12, 'xray', '{"reverse_fb": false}', 'running')
        returning id
        """,
    )
    ids["campaign_org"] = _val(
        conn,
        """
        insert into campaign_org (campaign_id, org_id, status, priority, p_qual)
        values (%s, %s, 'released', 0.8, 0.6) returning id
        """,
        (ids["campaign"], ids["org"]),
    )
    ids["verdict"] = _val(
        conn,
        """
        insert into verdict (org_id, condition_key, evidence_hash, prompt_version, model_id, verdict,
                             evidence_tier, confidence, last_event_date, tokens_in, tokens_out, cost_usd)
        values (%s, 'kids_events_v1', 'ev-hash-1', 'qualify@abc123', 'z-ai/glm-5.3-flash', 'yes',
                'A', 0.92, '2026-10-12', 2100, 180, 0.0003)
        returning id
        """,
        (ids["org"],),
    )
    conn.execute(
        "update campaign_org set status = 'qualified', verdict_id = %s where id = %s",
        (ids["verdict"], ids["campaign_org"]),
    )
    conn.execute(
        """
        insert into evidence (verdict_id, channel, url, quote_orig, quote_en, event_date, verified, rank)
        values (%s, 'web', 'https://mgb.org.rs/radionice', 'Дечја радионица у суботу',
                'Kids workshop on Saturday', '2026-10-12', true, 1),
               (%s, 'fb', 'https://facebook.com/mgb/posts/1', 'unverified quote', null,
                '2026-11-01', false, 0)
        """,
        (ids["verdict"], ids["verdict"]),
    )
    ids["person"] = _val(
        conn,
        """
        insert into person (org_id, campaign_id, full_name, name_latn, name_key, role_raw, role_norm,
                            persona_key, role_tier, source_type, source_url)
        values (%s, %s, 'Јована Петровић', 'Jovana Petrović', 'jovana petrovic', 'директорка', 'director',
                'director', 'T1', 'org_site', 'https://mgb.org.rs/o-nama')
        returning id
        """,
        (ids["org"], ids["campaign"]),
    )
    ids["contact"] = _val(
        conn,
        """
        insert into contact_point (org_id, person_id, channel, value, value_norm, email_class, provenance,
                                   source_url, verify_status, tier)
        values (%s, %s, 'email', 'Jovana.Petrovic@mgb.org.rs', 'jovana.petrovic@mgb.org.rs',
                'personal_work', 'org_published', 'https://mgb.org.rs/kontakt', 'valid', 'A1')
        returning id
        """,
        (ids["org"], ids["person"]),
    )
    ids["lead"] = _val(
        conn,
        """
        insert into lead (campaign_id, org_id, person_id, best_contact_id, tier, persona_key, score)
        values (%s, %s, %s, %s, 'A1', 'director', 0.9) returning id
        """,
        (ids["campaign"], ids["org"], ids["person"], ids["contact"]),
    )
    for est, actual, stage in ((0.002, 0.0021, "qualify"), (0.001, None, "qualify")):
        conn.execute(
            """
            insert into provider_call (provider, adapter, adapter_version, capability, purpose, campaign_id,
                                       org_id, stage, units, unit_type, est_usd, actual_usd, request_hash,
                                       cache_hit, status, latency_ms)
            values ('openrouter', 'openrouter_llm', '1.0.0', 'LLMTask', 'qualify', %s, %s, %s, 2280,
                    'tokens', %s, %s, 'sha256:abc', false, 'ok', 840)
            """,
            (ids["campaign"], ids["org"], stage, est, actual),
        )
    return ids


# ---------------------------------------------------------------------------------------------- structure


def test_extensions_installed(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    exts = {r[0] for r in db.execute("select extname from pg_extension")}
    assert "pg_trgm" in exts
    if pg.has_postgis:
        assert "postgis" in exts


def test_core_tables_present_and_compliance_layer_absent(db: psycopg.Connection[Any]) -> None:
    tables = {r[0] for r in db.execute("select tablename from pg_tables where schemaname = 'public'")}
    assert tables >= CORE_TABLES
    assert tables >= PROCRASTINATE_TABLES
    assert not (PARKED_COMPLIANCE_TABLES & tables)


def test_parked_policy_columns_absent(db: psycopg.Connection[Any]) -> None:
    cols = {
        (r[0], r[1])
        for r in db.execute(
            "select table_name, column_name from information_schema.columns where table_schema = 'public'"
        )
    }
    for table, col in [
        ("person", "lia_id"),
        ("person", "notice_sent_at"),
        ("person", "purge_after"),
        ("lead", "art14_source_text"),
        ("lead", "contact_by"),
    ]:
        assert (table, col) not in cols


def test_rls_enabled_on_every_public_table(db: psycopg.Connection[Any]) -> None:
    rows = db.execute(
        """
        select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'p') and not c.relrowsecurity
          and c.relname <> 'spatial_ref_sys'
        """
    ).fetchall()
    assert rows == []


def test_provider_call_columns_match_shared_contract(db: psycopg.Connection[Any]) -> None:
    rows = db.execute(
        """
        select column_name, data_type, is_nullable from information_schema.columns
        where table_schema = 'public' and table_name = 'provider_call' order by ordinal_position
        """
    ).fetchall()
    assert [tuple(r) for r in rows] == PROVIDER_CALL_COLUMNS


@pytest.mark.parametrize(
    ("table", "key"),
    [
        ("org_identifier", ("scheme", "value")),
        ("verdict", ("org_id", "condition_key", "evidence_hash", "prompt_version")),
        ("page", ("url_canonical", "content_hash")),
        ("social_profile", ("platform", "handle")),
        ("lead", ("campaign_id", "org_id", "person_id")),
        ("campaign_org", ("campaign_id", "org_id")),
        ("contact_point", ("org_id", "channel", "value_norm", "person_id")),
        ("source_record", ("adapter", "source_key", "payload_hash")),
        ("campaign_spec", ("campaign_id", "version")),
        ("suppression", ("kind", "value_hash")),
        ("domain_fact", ("domain",)),
    ],
)
def test_natural_keys(db: psycopg.Connection[Any], table: str, key: tuple[str, ...]) -> None:
    assert key in _unique_keys(db, table)


def test_lead_and_contact_keys_treat_nulls_as_equal(db: psycopg.Connection[Any]) -> None:
    rows = db.execute(
        """
        select c.conname, i.indnullsnotdistinct
        from pg_constraint c join pg_index i on i.indexrelid = c.conindid
        where c.conname in ('lead_campaign_org_person_key', 'contact_point_natural_key')
        """
    ).fetchall()
    assert dict(rows) == {"lead_campaign_org_person_key": True, "contact_point_natural_key": True}


def test_key_indexes(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    defs = {
        r[0]: r[1]
        for r in db.execute("select indexname, indexdef from pg_indexes where schemaname = 'public'")
    }
    assert "(campaign_id, status, priority DESC)" in defs["campaign_org_queue_idx"]
    for name in ("org_key_ascii_dj_trgm_idx", "org_key_ascii_d_trgm_idx"):
        assert "USING gin" in defs[name] and "gin_trgm_ops" in defs[name]
    if pg.has_postgis:
        assert "USING gist (geom)" in defs["org_geom_gist_idx"]


def test_geom_is_geography_point(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    if not pg.has_postgis:
        pytest.skip("postgis not available in the test image")
    coltype = _val(
        db,
        """
        select format_type(a.atttypid, a.atttypmod) from pg_attribute a
        where a.attrelid = 'org'::regclass and a.attname = 'geom'
        """,
    )
    assert coltype == "geography(Point,4326)"


def test_views_use_security_invoker(db: psycopg.Connection[Any]) -> None:
    rows = db.execute(
        "select relname, reloptions from pg_class where relkind = 'v' and relname like 'v\\_%'"
    ).fetchall()
    opts = dict(rows)
    assert set(opts) == {
        "v_campaign_funnel", "v_campaign_spend", "v_lead_export",
        "v_campaign_summary", "v_lead_list", "v_org_list",
    }  # fmt: skip
    assert all("security_invoker=true" in (o or []) for o in opts.values())


def test_procrastinate_functions_not_executable_by_console_roles(db: psycopg.Connection[Any]) -> None:
    rows = db.execute(
        """
        select p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'public' and p.proname like 'procrastinate\\_%'
          and (has_function_privilege('authenticated', p.oid, 'execute')
               or has_function_privilege('anon', p.oid, 'execute'))
        """
    ).fetchall()
    assert rows == []
    assert _val(db, "select count(*) from pg_proc where proname like 'procrastinate\\_%'") > 10


# ---------------------------------------------------------------------------------------------- behaviour


def test_smoke_insert_path_and_views(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    ids = _seed(db, pg.has_postgis)

    row = db.execute(
        """
        select org_name, person_name, contact_value, email_class, tier, verdict, evidence_quote,
               evidence_url, evidence_verified
        from v_lead_export where lead_id = %s
        """,
        (ids["lead"],),
    ).fetchone()
    assert row == (
        "Музеј града Београда",
        "Јована Петровић",
        "Jovana.Petrovic@mgb.org.rs",
        "personal_work",
        "A1",
        "yes",
        "Дечја радионица у суботу",
        "https://mgb.org.rs/radionice",
        True,
    )

    funnel = db.execute(
        "select status, n_orgs from v_campaign_funnel where campaign_id = %s", (ids["campaign"],)
    ).fetchall()
    assert funnel == [("qualified", 1)]

    spend = db.execute(
        """
        select provider, stage, n_calls, est_usd, actual_usd, spend_usd
        from v_campaign_spend where campaign_id = %s
        """,
        (ids["campaign"],),
    ).fetchone()
    assert spend is not None
    assert spend[:3] == ("openrouter", "qualify", 2)
    assert float(spend[3]) == pytest.approx(0.003)
    assert float(spend[4]) == pytest.approx(0.0021)
    assert float(spend[5]) == pytest.approx(0.0031)

    sim = _val(
        db, "select similarity(key_ascii_dj, %s) from org where id = %s", ("muzej grada beograd", ids["org"])
    )
    assert sim > 0.7
    if pg.has_postgis:
        near = _val(
            db,
            "select ST_DWithin(geom, 'SRID=4326;POINT(20.4580 44.8180)'::geography, 300) "
            "from org where id = %s",
            (ids["org"],),
        )
        assert near is True


def test_provider_call_accepts_every_status(db: psycopg.Connection[Any]) -> None:
    for status in ("ok", "error", "fallback", "budget_blocked"):
        db.execute(
            """
            insert into provider_call (provider, adapter, adapter_version, capability, purpose, unit_type,
                                       request_hash, status)
            values ('apify', 'apify_serp', '0.1', 'SERP', 'social_resolve', 'results', 'h', %s)
            """,
            (status,),
        )
    row = db.execute(
        "select count(*), bool_and(ts is not null and units = 0 and not cache_hit) from provider_call"
    ).fetchone()
    assert row == (4, True)


def test_python_vocabularies_accepted_by_constraints(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    """Every value the Python modules emit for a constrained column is insertable."""
    from typing import get_args

    from bizhack.email.classify import EmailClass
    from bizhack.email.tiering import TIERS, Provenance
    from bizhack.email.verify import VerifyStatus
    from bizhack.gateway.ledger import CallStatus
    from bizhack.lexicon.matcher import Band
    from bizhack.lexicon.model import PageKind
    from bizhack.lexicon.model import Tier as RoleTier
    from bizhack.normalise.text import Script

    ids = _seed(db, pg.has_postgis)
    for script in (s for s in get_args(Script) if s != "none"):
        db.execute("update org set script = %s where id = %s", (script, ids["org"]))
        db.execute(
            "insert into page (org_id, url_canonical, content_hash, script) values (%s, %s, 'h', %s)",
            (ids["org"], f"https://mgb.org.rs/script-{script}", script),
        )
    for role_tier in get_args(RoleTier):
        db.execute("update person set role_tier = %s where id = %s", (role_tier, ids["person"]))
    for band in get_args(Band):
        db.execute("update campaign_org set prefilter_band = %s where id = %s", (band, ids["campaign_org"]))
    for tier in TIERS:
        db.execute("update contact_point set tier = %s where id = %s", (tier, ids["contact"]))
        db.execute("update lead set tier = %s where id = %s", (tier, ids["lead"]))
    for email_class in get_args(EmailClass):
        db.execute("update contact_point set email_class = %s where id = %s", (email_class, ids["contact"]))
    for status in get_args(VerifyStatus):
        db.execute("update contact_point set verify_status = %s where id = %s", (status, ids["contact"]))
    for provenance in (*get_args(Provenance), "finder:icypeas", "vendor:companywall"):
        db.execute("update contact_point set provenance = %s where id = %s", (provenance, ids["contact"]))
    for kind in get_args(PageKind):
        db.execute(
            """
            insert into page (org_id, url_canonical, content_hash, kind, script)
            values (%s, %s, 'h', %s, 'Cyrl')
            """,
            (ids["org"], f"https://mgb.org.rs/{kind}", kind),
        )
    for status in get_args(CallStatus):
        db.execute(
            """
            insert into provider_call (provider, adapter, adapter_version, capability, purpose, unit_type,
                                       request_hash, status)
            values ('reoon', 'reoon', '1', 'email_verify', 'default', 'checks', 'h', %s)
            """,
            (status,),
        )


def test_country_pack_vocabularies_accepted_by_constraints(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    """Every country pack code, script and org_identifier scheme (lexicons/countries.yaml) is insertable,
    and a Greek-named org round-trips with the script detect_script gives it."""
    from typing import get_args

    from bizhack.countries import load_country_packs
    from bizhack.countries.model import ScriptCode
    from bizhack.normalise import detect_script, normalise_for_match, to_latin
    from bizhack.normalise.ids import RegistryScheme

    ids = _seed(db, pg.has_postgis)
    packs = load_country_packs()
    for code, pack in packs.items():
        db.execute("update org set country = %s where id = %s", (code, ids["org"]))
        db.execute("update campaign set country = %s where id = %s", (code, ids["campaign"]))
        db.execute(
            "insert into persona_pack (key, country, titles) values ('decision_makers', %s, '{}')",
            (pack.persona_pack,),
        )
        db.execute(
            """
            insert into source_record (adapter, adapter_version, source_key, country, payload_hash)
            values ('pack_check', '1', %s, %s, 'h')
            """,
            (f"src-{code}", code),
        )
    schemes = {s.scheme for pack in packs.values() for s in pack.id_schemes} | set(get_args(RegistryScheme))
    for scheme in sorted(schemes):
        db.execute(
            "insert into org_identifier (org_id, scheme, value) values (%s, %s, %s)",
            (ids["org"], scheme, f"v-{scheme}"),
        )
    for script in get_args(ScriptCode):
        db.execute("update org set script = %s where id = %s", (script, ids["org"]))
    name = "Μουσείο Ακρόπολης"
    row = db.execute(
        """
        insert into org (country, name_orig, script, name_latn, key_ascii_dj)
        values ('GR', %s, %s, %s, %s) returning script, name_latn
        """,
        (name, detect_script(name), to_latin(name, lang="el"), normalise_for_match(name)),
    ).fetchone()
    assert row == ("Grek", "Mouseio Akropolis")


@pytest.mark.parametrize("table", ["llm_cache", "serp_cache"])
def test_cache_tables_support_gateway_upsert(db: psycopg.Connection[Any], table: str) -> None:
    # Same statement shape as bizhack.gateway.cache.PostgresCache.
    upsert = f"""
        insert into {table} (key, value, created_at, expires_at)
        values (%s, %s, now(), now() + make_interval(secs => %s))
        on conflict (key) do update set value = excluded.value, created_at = excluded.created_at,
                                        expires_at = excluded.expires_at
    """
    db.execute(upsert, ("k1", Jsonb({"v": 1}), 60.0))
    db.execute(upsert, ("k1", Jsonb({"v": 2}), 60.0))
    rows = db.execute(
        f"select value from {table} where key = %s and (expires_at is null or expires_at > now())", ("k1",)
    ).fetchall()
    assert rows == [({"v": 2},)]


def test_uniqueness_violations(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    ids = _seed(db, pg.has_postgis)
    # Org-level leads (person_id null) are unique too: NULLS NOT DISTINCT.
    db.execute(
        "insert into lead (campaign_id, org_id, tier) values (%s, %s, 'D')", (ids["campaign"], ids["org"])
    )
    cases = [
        ("insert into lead (campaign_id, org_id, tier) values (%s, %s, 'D')", (ids["campaign"], ids["org"])),
        (
            "insert into org_identifier (org_id, scheme, value) values (%s, 'RS_MB', '07023014')",
            (ids["org"],),
        ),
        (
            """
            insert into verdict (org_id, condition_key, evidence_hash, prompt_version, verdict)
            values (%s, 'kids_events_v1', 'ev-hash-1', 'qualify@abc123', 'no')
            """,
            (ids["org"],),
        ),
        ("insert into campaign_org (campaign_id, org_id) values (%s, %s)", (ids["campaign"], ids["org"])),
    ]
    for sql, params in cases:
        with pytest.raises(errors.UniqueViolation), db.transaction():
            db.execute(sql, params)


def test_check_constraints_reject_bad_values(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    ids = _seed(db, pg.has_postgis)
    cases = [
        (
            """
            insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd,
                                  linkedin_mode)
            values ('x', 'RS', '{museum}', 'c', 10, 5, 'sales_nav')
            """,
            None,
        ),
        ("update campaign set status = 'launched' where id = %s", (ids["campaign"],)),
        ("update campaign_org set status = 'crawl_running' where id = %s", (ids["campaign_org"],)),
        ("update lead set tier = 'A3' where id = %s", (ids["lead"],)),
        ("update verdict set verdict = 'maybe' where id = %s", (ids["verdict"],)),
        ("update contact_point set email_class = 'work' where id = %s", (ids["contact"],)),
        ("update contact_point set provenance = 'guess' where id = %s", (ids["contact"],)),
        ("update provider_call set status = 'timeout'", None),
        ("update org set country = 'Serbia' where id = %s", (ids["org"],)),
        # A1..C are named-DM tiers and need a person.
        ("insert into lead (campaign_id, org_id, tier) values (%s, %s, 'B1')", (ids["campaign"], ids["org"])),
        # email_class only applies to email channels.
        (
            """
            insert into contact_point (org_id, channel, value, value_norm, email_class, provenance)
            values (%s, 'phone', '+381 11 123', '+38111123', 'role', 'org_published')
            """,
            (ids["org"],),
        ),
        # Long digit runs (OIB/JMBG-like) never belong in a name.
        (
            """
            insert into person (org_id, full_name, name_key, source_type)
            values (%s, 'Ana 0101990710006', 'ana', 'registry')
            """,
            (ids["org"],),
        ),
        # ... nor a 10-digit Bulgarian EGN (migration 0005).
        (
            """
            insert into person (org_id, full_name, name_key, source_type)
            values (%s, 'Иван Петров 7501020018', 'ivan petrov', 'registry')
            """,
            (ids["org"],),
        ),
        ("update org set script = 'Hani' where id = %s", (ids["org"],)),
        (
            "insert into page (org_id, url_canonical, content_hash, script) "
            "values (%s, 'https://x.gr', 'h', 'Greek')",
            (ids["org"],),
        ),
        ("insert into org_identifier (org_id, scheme, value) values (%s, 'gr_afm', '1')", (ids["org"],)),
    ]
    for sql, params in cases:
        with pytest.raises(errors.CheckViolation), db.transaction():
            db.execute(sql, params)


def test_updated_at_trigger(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    ids = _seed(db, pg.has_postgis)
    db.execute(
        "update campaign_org set updated_at = '2000-01-01', status = 'social_pending' where id = %s",
        (ids["campaign_org"],),
    )
    assert _val(
        db, "select updated_at > '2001-01-01' from campaign_org where id = %s", (ids["campaign_org"],)
    )


def test_rls_for_console_roles(db: psycopg.Connection[Any], pg: PgEnv) -> None:
    ids = _seed(db, pg.has_postgis)
    draft_sql = """
        insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd, status)
        values ('draft', 'HR', '{museum}', 'c', 10, 5, %s) returning id
    """

    db.execute("set role authenticated")
    for table in AUTHENTICATED_READABLE:
        db.execute(f"select count(*) from {table}")
    assert _val(db, "select count(*) from v_lead_export") == 1
    assert _val(db, "select count(*) from v_campaign_funnel") == 1
    assert float(_val(db, "select sum(spend_usd) from v_campaign_spend")) == pytest.approx(0.0031)

    draft_id = _val(db, draft_sql, ("draft",))
    db.execute("update campaign set budget_usd = 20 where id = %s", (draft_id,))
    # Non-draft campaigns are invisible to UPDATE; drafts cannot be promoted from the console.
    assert db.execute("update campaign set name = 'x' where id = %s", (ids["campaign"],)).rowcount == 0
    for sql, params in [
        (draft_sql, ("approved",)),
        ("update campaign set status = 'approved' where id = %s", (draft_id,)),
    ]:
        with pytest.raises(errors.InsufficientPrivilege, match="row-level security"), db.transaction():
            db.execute(sql, params)

    task_id = _val(
        db, "insert into manual_task (kind, lead_id) values ('linkedin', %s) returning id", (ids["lead"],)
    )
    db.execute("update manual_task set status = 'done', outcome = 'found' where id = %s", (task_id,))

    denied = [
        "select * from source_record",
        "select * from provider_route",
        "select request_hash from provider_call",
        "select * from procrastinate_jobs",
        "insert into org (country, name_orig) values ('RS', 'x')",
        "delete from campaign",
        "delete from manual_task",
    ]
    for sql in denied:
        with pytest.raises(errors.InsufficientPrivilege), db.transaction():
            db.execute(sql)

    db.execute("reset role")
    db.execute("set role anon")
    for sql in ["select * from org", "select * from v_lead_export", "select * from campaign"]:
        with pytest.raises(errors.InsufficientPrivilege), db.transaction():
            db.execute(sql)

    db.execute("reset role")
    db.execute("set role service_role")
    assert _val(db, "select count(*) from provider_call where request_hash is not null") == 2
    assert _val(db, "select count(*) from source_record") == 0
    db.execute("reset role")


# ---------------------------------------------------------------------------------------------- helpers


async def test_get_pool_against_database(pg: PgEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    from bizhack.db import conn

    monkeypatch.setattr(conn, "_pool", None)
    monkeypatch.setenv("DATABASE_URL", pg.url)
    pool = await conn.get_pool()
    try:
        assert await conn.get_pool() is pool
        async with pool.connection() as aconn:
            cur = await aconn.execute("select to_regclass('public.provider_call') is not null")
            assert await cur.fetchone() == (True,)
    finally:
        await conn.close_pool()
    assert conn._pool is None


async def test_queue_app_defers_job(pg: PgEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    from bizhack.db.queue import app

    monkeypatch.setenv("DATABASE_URL", pg.url)
    async with app.open_async():
        job_id = await app.configure_task("bizhack.smoke", queue="default").defer_async(org_ids=["a", "b"])
    with psycopg.connect(pg.url) as conn:
        row = conn.execute(
            "select task_name, queue_name, status::text, args from procrastinate_jobs where id = %s",
            (job_id,),
        ).fetchone()
        conn.execute("delete from procrastinate_jobs where id = %s", (job_id,))
    assert row is not None
    assert row[:3] == ("bizhack.smoke", "default", "todo")
    assert (row[3] if isinstance(row[3], dict) else json.loads(row[3])) == {"org_ids": ["a", "b"]}
