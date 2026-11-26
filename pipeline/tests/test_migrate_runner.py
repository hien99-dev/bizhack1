"""bizhack.db.migrate: discovery, statement splitting, and the runner against throwaway databases."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

import psycopg
import pytest

from bizhack.db import migrate as m

REPO_MIGRATIONS = m.DEFAULT_MIGRATIONS_DIR


# ---------------------------------------------------------------------------------------------- no database


def test_default_dir_is_repo_db_migrations_and_supabase_links_to_it() -> None:
    assert Path(__file__).resolve().parents[2] / "db" / "migrations" == REPO_MIGRATIONS
    link = REPO_MIGRATIONS.parents[1] / "supabase" / "migrations"
    assert link.resolve() == REPO_MIGRATIONS.resolve()


def test_discover_orders_by_version_and_checksums() -> None:
    migs = m.discover()
    assert [x.version for x in migs] == sorted((x.version for x in migs), key=int)
    assert migs[0].filename == "20261125000001_init.sql"
    assert all(len(x.checksum) == 64 and x.transactional for x in migs)
    assert migs[-1].name == "console"


def test_discover_rejects_bad_names_and_duplicates(tmp_path: Path) -> None:
    (tmp_path / "001_a.sql").write_text("select 1;")
    (tmp_path / "notes.sql").write_text("")
    with pytest.raises(m.MigrationError, match="bad migration file name"):
        m.discover(tmp_path)
    (tmp_path / "notes.sql").unlink()
    (tmp_path / "001_b.sql").write_text("select 2;")
    with pytest.raises(m.MigrationError, match="duplicate migration version 001"):
        m.discover(tmp_path)
    with pytest.raises(m.MigrationError, match="not found"):
        m.discover(tmp_path / "missing")


def test_env_overrides_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIZHACK_MIGRATIONS_DIR", str(tmp_path))
    assert m.migrations_dir() == tmp_path
    assert m.migrations_dir("x") == Path("x")


def test_checksum_ignores_line_endings() -> None:
    assert m.checksum("a;\r\nb;\r\n") == m.checksum("a;\nb;\n")
    assert m.checksum("a;") != m.checksum("b;")


def test_no_transaction_marker(tmp_path: Path) -> None:
    (tmp_path / "001_plain.sql").write_text("select 1;")
    (tmp_path / "002_conc.sql").write_text("-- bizhack:no-transaction\ncreate index concurrently x on t (a);")
    assert [x.transactional for x in m.discover(tmp_path)] == [True, False]


def test_split_statements_respects_quotes_comments_and_dollar_bodies() -> None:
    sql = """
    -- a comment; with a semicolon
    create table t (a text default 'x;y', "we;ird" int);
    /* block; comment /* nested; */ still; */
    do $body$ begin perform 1; perform 'a;b'; end $body$;
    create function f() returns int language sql as $$ select 1; $$;
    insert into t (a) values ('it''s; fine');
    select 1
    """
    stmts = m.split_statements(sql)
    assert len(stmts) == 5
    assert stmts[0].endswith("""create table t (a text default 'x;y', "we;ird" int)""")
    assert stmts[1].startswith("/* block") and "perform 'a;b'; end $body$" in stmts[1]
    assert stmts[2].endswith("$$ select 1; $$")
    assert stmts[3] == "insert into t (a) values ('it''s; fine')"
    assert stmts[4] == "select 1"
    assert m.split_statements("-- only a comment\n;\n") == []


@pytest.mark.parametrize(
    ("url", "local"),
    [
        ("postgresql://u:p@localhost:54330/db", True),
        ("postgresql://u:p@127.0.0.1/db", True),
        ("postgresql://u:p@[::1]:5432/db", True),
        ("postgresql:///db?host=/var/run/postgresql", True),
        ("host=localhost,127.0.0.1 dbname=x", True),
        ("postgresql://u:p@db.abc.supabase.co:5432/postgres", False),
        ("postgresql://u:p@localhost,db.example.com/x", False),
        ("postgresql://u:p@localhost/x?hostaddr=10.0.0.5", False),
    ],
)
def test_is_local_conninfo(url: str, local: bool) -> None:
    assert m.is_local_conninfo(url) is local


def test_redact_drops_password() -> None:
    assert (
        m.redact("postgresql://bizhack:s3cret@localhost:54330/bizhack")
        == "postgresql://bizhack@localhost:54330/bizhack"
    )


def test_reset_refuses_remote_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(m.ALLOW_REMOTE_RESET_ENV, raising=False)
    with pytest.raises(m.MigrationError, match="refusing to reset non-local"):
        m.reset("postgresql://u:p@db.abc.supabase.co:5432/postgres")


# ---------------------------------------------------------------------------------------------- database

pytestmark_db = pytest.mark.db


def _copy_migrations(tmp_path: Path, upto: int | None = None) -> Path:
    target = tmp_path / "migrations"
    target.mkdir()
    for path in sorted(REPO_MIGRATIONS.glob("*.sql"))[:upto]:
        shutil.copy(path, target / path.name)
    return target


def _scalar(url: str, sql: str, params: Any = None) -> Any:
    with psycopg.connect(url) as conn:
        row = conn.execute(sql, params).fetchone()
    return row[0] if row else None


@pytestmark_db
def test_template_migrated_on_vanilla_postgres(pg_server: Any, pg_url: str) -> None:
    # The template was migrated before any Supabase role existed: the overlay was skipped.
    res = pg_server.template_result
    assert [x.filename for x in res.applied] == [x.filename for x in m.discover()]
    assert any("Supabase roles not present" in n for n in res.notices)
    assert _scalar(pg_url, "select count(*) from pg_policies") == 0
    assert all(s.state == "applied" for s in m.status(pg_url))
    extensions = _scalar(pg_url, "select array_agg(extname::text order by extname) from pg_extension")
    assert {"pg_trgm", "postgis"} <= set(extensions)


@pytestmark_db
def test_supabase_overlay_applies_when_roles_exist(pg_url_supabase: str) -> None:
    policies = _scalar(pg_url_supabase, "select array_agg(policyname::text) from pg_policies")
    assert {"campaign_read", "command_insert_pending", "app_settings_update", "org_identifier_read"} <= set(
        policies
    )
    assert _scalar(pg_url_supabase, "select has_table_privilege('authenticated', 'v_lead_list', 'select')")
    assert not _scalar(pg_url_supabase, "select has_table_privilege('authenticated', 'blob', 'select')")
    assert not _scalar(pg_url_supabase, "select has_table_privilege('anon', 'v_org_list', 'select')")


@pytestmark_db
def test_migrate_fresh_then_noop_then_status(pg_fresh_db: Any) -> None:
    url = pg_fresh_db(migrated=False)
    applied: list[str] = []
    res = m.migrate(url, on_applied=lambda mig, ms: applied.append(mig.filename))
    assert applied == [x.filename for x in m.discover()] == [x.filename for x in res.applied]
    rows = _scalar(url, "select count(*) from schema_migrations")
    assert rows == len(applied)
    assert _scalar(url, "select bool_and(execution_ms >= 0 and length(checksum) = 64) from schema_migrations")
    assert _scalar(url, "select relrowsecurity from pg_class where relname = 'schema_migrations'") is True
    again = m.migrate(url)
    assert again.applied == [] and again.pending == []
    assert {s.state for s in m.status(url)} == {"applied"}


@pytestmark_db
def test_dry_run_applies_nothing(pg_fresh_db: Any, tmp_path: Path) -> None:
    url = pg_fresh_db(migrated=False)
    res = m.migrate(url, dry_run=True)
    assert res.dry_run and len(res.pending) == len(m.discover()) and res.applied == []
    assert _scalar(url, "select to_regclass('public.schema_migrations')") is None
    assert _scalar(url, "select to_regclass('public.org')") is None


@pytestmark_db
def test_incremental_apply_and_checksum_drift(pg_fresh_db: Any, tmp_path: Path) -> None:
    url = pg_fresh_db(migrated=False)
    mdir = _copy_migrations(tmp_path, upto=2)
    assert len(m.migrate(url, mdir).applied) == 2
    (mdir / "20261126000099_extra.sql").write_text("create table extra_thing (id int primary key);\n")
    states = {s.version: s.state for s in m.status(url, mdir)}
    assert states["20261126000099"] == "pending"
    assert [x.name for x in m.migrate(url, mdir).applied] == ["extra"]

    # Editing an applied file is detected and blocks further migrations.
    first = sorted(mdir.glob("*.sql"))[0]
    first.write_text(first.read_text() + "\n-- edited\n")
    assert {s.version: s.state for s in m.status(url, mdir)}["20261125000001"] == "changed"
    (mdir / "20261126000100_more.sql").write_text("select 1;\n")
    with pytest.raises(m.MigrationError, match=r"20261125000001_init \(changed\)"):
        m.migrate(url, mdir)
    assert _scalar(url, "select count(*) from schema_migrations where version = '20261126000100'") == 0

    # A recorded migration whose file vanished is reported as missing.
    first.unlink()
    assert {s.version: s.state for s in m.status(url, mdir)}["20261125000001"] == "missing"


@pytestmark_db
def test_failing_migration_rolls_back_its_file_only(pg_fresh_db: Any, tmp_path: Path) -> None:
    url = pg_fresh_db(migrated=False)
    mdir = tmp_path / "m"
    mdir.mkdir()
    (mdir / "001_ok.sql").write_text("create table ok_t (id int);\n")
    (mdir / "002_bad.sql").write_text("create table half_t (id int);\n\nselect * from no_such_table;\n")
    with pytest.raises(m.MigrationError, match=r"002_bad.sql \(line 3\).*no_such_table"):
        m.migrate(url, mdir)
    assert _scalar(url, "select to_regclass('public.ok_t') is not null") is True
    assert _scalar(url, "select to_regclass('public.half_t')") is None  # rolled back with its file
    assert _scalar(url, "select array_agg(version) from schema_migrations") == ["001"]


@pytestmark_db
def test_no_transaction_file_runs_statements_individually(pg_fresh_db: Any, tmp_path: Path) -> None:
    url = pg_fresh_db(migrated=False)
    mdir = tmp_path / "m"
    mdir.mkdir()
    (mdir / "001_t.sql").write_text("create table nt (a int, b text);\n")
    # create index concurrently cannot run inside a transaction block (nor a multi-statement query).
    (mdir / "002_idx.sql").write_text(
        "-- bizhack:no-transaction\ncreate index concurrently nt_a_idx on nt (a);\n"
        "create index concurrently nt_b_idx on nt (b);\n"
    )
    res = m.migrate(url, mdir)
    assert [x.transactional for x in res.applied] == [True, False]
    assert _scalar(url, "select count(*) from pg_indexes where tablename = 'nt'") == 2


@pytestmark_db
def test_advisory_lock_serialises_runners(pg_fresh_db: Any, tmp_path: Path) -> None:
    url = pg_fresh_db(migrated=False)
    mdir = tmp_path / "m"
    mdir.mkdir()
    (mdir / "001_t.sql").write_text("create table lock_t (id int);\n")
    with psycopg.connect(url, autocommit=True) as holder:
        holder.execute("select pg_advisory_lock(%s)", (m.ADVISORY_LOCK_KEY,))
        with pytest.raises(m.MigrationError, match="holds the lock"):
            m.migrate(url, mdir, lock_timeout_s=0.5)
        # A runner that waits gets the lock once it is released.
        result: dict[str, Any] = {}
        t = threading.Thread(target=lambda: result.setdefault("r", m.migrate(url, mdir, lock_timeout_s=10)))
        t.start()
        holder.execute("select pg_advisory_unlock(%s)", (m.ADVISORY_LOCK_KEY,))
        t.join(15)
    assert [x.name for x in result["r"].applied] == ["t"]


@pytestmark_db
def test_reset_drops_everything_and_remigrates(pg_fresh_db: Any) -> None:
    url = pg_fresh_db(migrated=True)
    with psycopg.connect(url) as conn:
        conn.execute(
            "insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd) "
            "values ('x', 'RS', '{hotel}', 'c', 1, 1)"
        )
    res = m.reset(url)
    assert res is not None and len(res.applied) == len(m.discover())
    assert _scalar(url, "select count(*) from campaign") == 0
    assert _scalar(url, "select count(*) from app_settings") == 1
    assert m.reset(url, migrate_after=False) is None
    assert _scalar(url, "select to_regclass('public.campaign')") is None
    assert _scalar(url, "select count(*) from pg_namespace where nspname = 'public'") == 1


@pytestmark_db
def test_migrate_accepts_autocommit_connection_only(pg_url: str) -> None:
    with psycopg.connect(pg_url) as conn, pytest.raises(ValueError, match="autocommit"):
        m.status(conn)
    with psycopg.connect(pg_url, autocommit=True) as conn:
        assert {s.state for s in m.status(conn)} == {"applied"}
