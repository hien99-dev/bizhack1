"""``bizhack db ...`` commands via Typer's CliRunner, plus the root CLI's sub-app wiring."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest
from typer.testing import CliRunner

from bizhack import cli as root
from bizhack.cli import app
from bizhack.db import cli as db_cli

runner = CliRunner()


def test_root_cli_mounts_groups() -> None:
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0 and "db" in res.output and "worker" in res.output
    for args in (["db", "--help"], ["worker", "--help"]):
        out = runner.invoke(app, args).output
        assert "Usage" in out
    db_help = runner.invoke(app, ["db", "--help"]).output
    for command in ("migrate", "status", "reset", "seed-routes", "seed-demo"):
        assert command in db_help
    assert "commands" in runner.invoke(app, ["worker", "--help"]).output


def test_optional_subapp_import_rules() -> None:
    assert root._import_optional("bizhack.no_such_package.cli") is None
    assert root._import_optional("bizhack.db.no_such_module") is None
    assert root._import_optional("bizhack.db.cli") is db_cli


def test_database_url_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(db_cli, "DOTENV", tmp_path / ".env")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(Exception, match="DATABASE_URL is not set"):
        db_cli.resolve_database_url()
    (tmp_path / ".env").write_text("# c\nOTHER=1\nDATABASE_URL='postgresql://a@h/db'\n")
    assert db_cli.resolve_database_url() == "postgresql://a@h/db"
    monkeypatch.setenv("DATABASE_URL", "postgresql://env@h/db")
    assert db_cli.resolve_database_url() == "postgresql://env@h/db"
    assert db_cli.resolve_database_url("postgresql://x@h/db") == "postgresql://x@h/db"


def test_reset_needs_yes_and_local_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BIZHACK_ALLOW_REMOTE_RESET", raising=False)
    res = runner.invoke(app, ["db", "reset", "--database-url", "postgresql://u:secret@localhost:1/x"])
    assert res.exit_code == 2 and "without --yes" in res.output and "secret" not in res.output
    res = runner.invoke(
        app, ["db", "reset", "--yes", "--database-url", "postgresql://u:secret@db.example.com/x"]
    )
    assert res.exit_code == 1 and "refusing to reset non-local" in res.output and "secret" not in res.output


@pytest.mark.db
def test_db_commands_end_to_end(pg_fresh_db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    url = pg_fresh_db(migrated=False)
    monkeypatch.setenv("DATABASE_URL", url)

    res = runner.invoke(app, ["db", "status", "--check"])
    assert res.exit_code == 1 and "pending" in res.output
    res = runner.invoke(app, ["db", "migrate", "--dry-run"])
    assert res.exit_code == 0 and "pending (dry run, nothing applied)" in res.output
    res = runner.invoke(app, ["db", "migrate"])
    assert res.exit_code == 0, res.output
    assert "applied 20261126000006_console.sql" in res.output and "notice:" in res.output
    # (Which notices appear depends on whether pg_url_supabase already created the cluster-wide
    # Supabase roles in this session; the vanilla skip notice is asserted in test_migrate_runner.)
    assert "bizhack-test" not in res.output  # password never printed
    res = runner.invoke(app, ["db", "status", "--check"])
    assert res.exit_code == 0 and "0 pending" in res.output

    res = runner.invoke(app, ["db", "seed-routes"])
    assert res.exit_code == 0 and "provider routes" in res.output
    res = runner.invoke(app, ["db", "seed-demo"])
    assert res.exit_code == 0 and "60 org" in res.output and "26 lead" in res.output
    res = runner.invoke(app, ["db", "seed-demo"])
    assert res.exit_code == 0 and "already loaded" in res.output
    res = runner.invoke(app, ["db", "seed-demo", "--reset"])
    assert res.exit_code == 0 and "26 lead" in res.output

    res = runner.invoke(app, ["db", "reset", "--yes"])
    assert res.exit_code == 0 and "migrations applied" in res.output
    with psycopg.connect(url) as conn:
        assert conn.execute("select count(*) from lead").fetchone() == (0,)
        assert conn.execute("select count(*) from schema_migrations").fetchone()[0] >= 6  # type: ignore[index]
