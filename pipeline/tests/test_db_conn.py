"""Unit tests for bizhack.db helpers and migration files (no database needed)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from procrastinate.schema import SchemaManager

from bizhack.db import conn

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


@pytest.fixture(autouse=True)
def _reset_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conn, "_pool", None)


def test_database_url_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        conn.database_url()
    monkeypatch.setenv("DATABASE_URL", "   ")
    with pytest.raises(RuntimeError):
        conn.database_url()


def test_database_url_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", " postgresql://u:p@h:5432/db \n")
    assert conn.database_url() == "postgresql://u:p@h:5432/db"


def test_pool_max_size(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DB_POOL_MAX_SIZE", raising=False)
    assert conn.pool_max_size() == conn.DEFAULT_POOL_MAX_SIZE == 5
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "")  # as copied from .env.example
    assert conn.pool_max_size() == conn.DEFAULT_POOL_MAX_SIZE
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "2")
    assert conn.pool_max_size() == 2
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "0")
    with pytest.raises(ValueError):
        conn.pool_max_size()


async def test_get_pool_without_url_fails_and_caches_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        await conn.get_pool()
    assert conn._pool is None


async def test_close_pool_is_noop_without_pool() -> None:
    await conn.close_pool()
    assert conn._pool is None


def test_queue_app_imports_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from bizhack.db import queue

    assert isinstance(queue.TASK_MODULES, tuple)
    # conninfo is resolved lazily by psycopg_pool when the worker connects.
    assert queue.app.connector._pool_args["conninfo"] is conn.database_url


def test_migrations_are_uniquely_timestamped_and_ordered() -> None:
    names = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    assert names[:4] == [
        "20261125000001_init.sql",
        "20261125000002_views.sql",
        "20261125000003_procrastinate.sql",
        "20261125000004_procrastinate_rls.sql",
    ]
    stamps = [n.split("_", 1)[0] for n in names]
    assert all(re.fullmatch(r"\d{14}", s) for s in stamps)
    assert len(set(stamps)) == len(stamps)


def test_procrastinate_migration_matches_installed_library() -> None:
    text = (MIGRATIONS_DIR / "20261125000003_procrastinate.sql").read_text(encoding="utf-8")
    body = text[text.index("-- Procrastinate Schema") :]
    assert body.strip() == SchemaManager.get_schema().strip(), (
        "procrastinate version changed: add a migration from its migration scripts"
    )


def test_init_migration_skips_compliance_layer() -> None:
    sql = (MIGRATIONS_DIR / "20261125000001_init.sql").read_text(encoding="utf-8").lower()
    code = "\n".join(line.split("--", 1)[0] for line in sql.splitlines())
    for name in (
        "jurisdiction_policy",
        "lia_record",
        "notice_template",
        "dsar_request",
        "export_audit",
        "registry_person_staging",
        "lia_id",
        "notice_sent_at",
        "purge_after",
        "art14_source_text",
        "contact_by",
    ):
        assert name not in code, name
