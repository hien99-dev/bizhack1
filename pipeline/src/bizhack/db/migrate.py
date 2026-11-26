"""Plain-SQL migration runner for any PostgreSQL 16+ (local Docker, Supabase, other managed hosts).

Files ``db/migrations/<version>_<name>.sql`` are applied in version order and recorded in
``public.schema_migrations`` (version, name, sha256 checksum, timing). A session advisory lock
serialises concurrent runners. Each file runs in its own transaction unless its first lines carry
the marker ``-- bizhack:no-transaction`` (then each statement autocommits, e.g. for
``create index concurrently``).

An applied file whose checksum changed is an error (``MigrationError``): add a new migration
instead, or ``bizhack db reset --yes`` a local database.
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

# pipeline/src/bizhack/db/migrate.py -> repo root
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MIGRATIONS_DIR = REPO_ROOT / "db" / "migrations"
NO_TRANSACTION_MARKER = "-- bizhack:no-transaction"
# Arbitrary constant: pg_advisory_lock key shared by every BizHack migration runner.
ADVISORY_LOCK_KEY = 4_217_390_118_204_601
LOCAL_HOSTS = frozenset({"", "localhost", "127.0.0.1", "::1"})
ALLOW_REMOTE_RESET_ENV = "BIZHACK_ALLOW_REMOTE_RESET"

_FILENAME = re.compile(r"^(?P<version>\d+)_(?P<name>[A-Za-z0-9_\-]+)\.sql$")

SCHEMA_MIGRATIONS_DDL = """
create table if not exists public.schema_migrations (
  version      text primary key,
  name         text not null,
  checksum     text not null,
  applied_at   timestamptz not null default now(),
  execution_ms integer not null default 0,
  applied_by   text not null default current_user
);
alter table public.schema_migrations enable row level security;
"""

type State = Literal["applied", "pending", "changed", "missing"]
type NoticeHandler = Callable[[str], None]


class MigrationError(RuntimeError):
    """A migration could not be applied, or the recorded history does not match the files."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    name: str
    path: Path
    sql: str
    checksum: str
    transactional: bool

    @property
    def filename(self) -> str:
        return self.path.name


@dataclass(frozen=True, slots=True)
class AppliedMigration:
    version: str
    name: str
    checksum: str
    applied_at: datetime
    execution_ms: int


@dataclass(frozen=True, slots=True)
class MigrationStatus:
    version: str
    name: str
    state: State
    migration: Migration | None
    applied: AppliedMigration | None


@dataclass(slots=True)
class MigrateResult:
    applied: list[Migration] = field(default_factory=list)
    pending: list[Migration] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    dry_run: bool = False


# --------------------------------------------------------------------------------------- discovery


def migrations_dir(directory: str | Path | None = None) -> Path:
    """``directory``, else ``$BIZHACK_MIGRATIONS_DIR``, else ``<repo>/db/migrations``."""
    if directory is not None:
        return Path(directory)
    env = os.environ.get("BIZHACK_MIGRATIONS_DIR", "").strip()
    return Path(env) if env else DEFAULT_MIGRATIONS_DIR


def checksum(text: str) -> str:
    """sha256 hex of the file text with line endings normalised to LF."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _is_transactional(text: str) -> bool:
    head = text.lstrip().splitlines()[:5]
    return not any(line.strip().lower() == NO_TRANSACTION_MARKER for line in head)


def discover(directory: str | Path | None = None) -> list[Migration]:
    """Migration files in version order. Unrecognised ``*.sql`` names and duplicate versions are errors."""
    root = migrations_dir(directory)
    if not root.is_dir():
        raise MigrationError(f"migrations directory not found: {root}")
    found: dict[str, Migration] = {}
    for path in sorted(root.glob("*.sql")):
        m = _FILENAME.match(path.name)
        if m is None:
            raise MigrationError(f"bad migration file name {path.name!r} (want <digits>_<name>.sql)")
        text = path.read_text(encoding="utf-8")
        mig = Migration(
            version=m["version"],
            name=m["name"],
            path=path,
            sql=text,
            checksum=checksum(text),
            transactional=_is_transactional(text),
        )
        if mig.version in found:
            raise MigrationError(
                f"duplicate migration version {mig.version}: {found[mig.version].filename}, {path.name}"
            )
        found[mig.version] = mig
    return sorted(found.values(), key=lambda x: (int(x.version), x.version))


# --------------------------------------------------------------------------------------- SQL helpers


def split_statements(text: str) -> list[str]:
    """Split SQL on top-level semicolons (quotes, dollar quotes and comments respected)."""
    out: list[str] = []
    buf: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "-" and nxt == "-":
            j = text.find("\n", i)
            j = n if j == -1 else j
            buf.append(text[i:j])
            i = j
        elif ch == "/" and nxt == "*":
            depth, j = 1, i + 2
            while j < n and depth:
                if text.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            buf.append(text[i:j])
            i = j
        elif ch in ("'", '"'):
            j = i + 1
            while j < n:
                if text[j] == ch:
                    if j + 1 < n and text[j + 1] == ch:  # doubled quote
                        j += 2
                        continue
                    break
                j += 1
            buf.append(text[i : j + 1])
            i = j + 1
        elif ch == "$" and (m := re.match(r"\$([A-Za-z_][A-Za-z0-9_]*)?\$", text[i:])):
            tag = m.group(0)
            end = text.find(tag, i + len(tag))
            end = n if end == -1 else end + len(tag)
            buf.append(text[i:end])
            i = end
        elif ch == ";":
            stmt = "".join(buf).strip()
            if _has_code(stmt):
                out.append(stmt)
            buf = []
            i += 1
        else:
            buf.append(ch)
            i += 1
    stmt = "".join(buf).strip()
    if _has_code(stmt):
        out.append(stmt)
    return out


def _has_code(stmt: str) -> bool:
    no_line_comments = re.sub(r"--[^\n]*", "", stmt)
    return bool(re.sub(r"/\*.*?\*/", "", no_line_comments, flags=re.S).strip())


def _line_of(text: str, position: int | None) -> int | None:
    if not position:
        return None
    return text.count("\n", 0, max(position - 1, 0)) + 1


def is_local_conninfo(conninfo: str) -> bool:
    """True when every host of the connection string is loopback or a Unix socket directory."""
    params = conninfo_to_dict(conninfo)
    hosts = [h.strip() for h in str(params.get("host") or "").split(",")]
    addrs = [h.strip() for h in str(params.get("hostaddr") or "").split(",") if h.strip()]
    return all(h in LOCAL_HOSTS or h.startswith("/") for h in hosts) and all(a in LOCAL_HOSTS for a in addrs)


def redact(conninfo: str) -> str:
    """Connection string without the password (for logs and CLI output)."""
    params = conninfo_to_dict(conninfo)
    host = params.get("host") or "localhost"
    port = params.get("port") or "5432"
    user = params.get("user") or ""
    db = params.get("dbname") or ""
    return f"postgresql://{user}@{host}:{port}/{db}"


# --------------------------------------------------------------------------------------- runner

type Conn = psycopg.Connection[Any]


@contextmanager
def _connect(target: str | Conn) -> Iterator[Conn]:
    if isinstance(target, psycopg.Connection):
        if not target.autocommit:
            raise ValueError("pass an autocommit connection (each migration opens its own transaction)")
        yield target
        return
    with psycopg.connect(target, autocommit=True, application_name="bizhack-migrate") as conn:
        yield conn


@contextmanager
def advisory_lock(conn: Conn, *, timeout_s: float = 60.0) -> Iterator[None]:
    """Hold the session-level migration lock; raise ``MigrationError`` after ``timeout_s``."""
    deadline = time.monotonic() + timeout_s
    while True:
        row = conn.execute("select pg_try_advisory_lock(%s)", (ADVISORY_LOCK_KEY,)).fetchone()
        if row and row[0]:
            break
        if time.monotonic() >= deadline:
            raise MigrationError(f"another migration runner holds the lock (waited {timeout_s:.0f}s)")
        time.sleep(0.25)
    try:
        yield
    finally:
        if not conn.closed:
            conn.execute("select pg_advisory_unlock(%s)", (ADVISORY_LOCK_KEY,))


def _ensure_table(conn: Conn) -> None:
    exists = conn.execute("select to_regclass('public.schema_migrations') is not null").fetchone()
    if not (exists and exists[0]):
        with conn.transaction():
            conn.execute(SCHEMA_MIGRATIONS_DDL)


def applied_migrations(conn: Conn) -> dict[str, AppliedMigration]:
    """Rows of ``schema_migrations`` (empty when the table does not exist yet)."""
    exists = conn.execute("select to_regclass('public.schema_migrations') is not null").fetchone()
    if not (exists and exists[0]):
        return {}
    rows = conn.execute(
        "select version, name, checksum, applied_at, execution_ms from public.schema_migrations"
    ).fetchall()
    return {r[0]: AppliedMigration(*r) for r in rows}


def _statuses(files: Sequence[Migration], applied: dict[str, AppliedMigration]) -> list[MigrationStatus]:
    out: list[MigrationStatus] = []
    for mig in files:
        rec = applied.get(mig.version)
        if rec is None:
            state: State = "pending"
        elif rec.checksum != mig.checksum:
            state = "changed"
        else:
            state = "applied"
        out.append(MigrationStatus(mig.version, mig.name, state, mig, rec))
    known = {m.version for m in files}
    for version, rec in applied.items():
        if version not in known:
            out.append(MigrationStatus(version, rec.name, "missing", None, rec))
    return sorted(out, key=lambda s: (int(s.version), s.version))


def status(target: str | Conn, directory: str | Path | None = None) -> list[MigrationStatus]:
    """Every migration file and every recorded migration with its state.

    ``applied``: recorded with the same checksum; ``pending``: not applied; ``changed``: applied but
    the file differs; ``missing``: recorded but the file is gone.
    """
    files = discover(directory)
    with _connect(target) as conn:
        return _statuses(files, applied_migrations(conn))


def _apply(conn: Conn, mig: Migration) -> int:
    started = time.monotonic()
    try:
        if mig.transactional:
            with conn.transaction():
                conn.execute(mig.sql.encode("utf-8"))  # bytes: no client-side placeholder parsing
                _record(conn, mig, started)
        else:
            for stmt in split_statements(mig.sql):
                conn.execute(stmt.encode("utf-8"))
            with conn.transaction():
                _record(conn, mig, started)
    except psycopg.Error as exc:
        diag = exc.diag
        line = (
            _line_of(mig.sql, int(diag.statement_position))
            if mig.transactional and diag.statement_position
            else None
        )
        where = f" (line {line})" if line else ""
        detail = f"\n{diag.context}" if diag.context else ""
        raise MigrationError(f"{mig.filename}{where}: {exc.sqlstate or ''} {exc}".rstrip() + detail) from exc
    return int((time.monotonic() - started) * 1000)


def _record(conn: Conn, mig: Migration, started: float) -> None:
    conn.execute(
        """
        insert into public.schema_migrations (version, name, checksum, execution_ms)
        values (%s, %s, %s, %s)
        """,
        (mig.version, mig.name, mig.checksum, int((time.monotonic() - started) * 1000)),
    )


def migrate(
    target: str | Conn,
    directory: str | Path | None = None,
    *,
    dry_run: bool = False,
    lock_timeout_s: float = 60.0,
    on_notice: NoticeHandler | None = None,
    on_applied: Callable[[Migration, int], None] | None = None,
) -> MigrateResult:
    """Apply every pending migration in order under the advisory lock.

    Raises ``MigrationError`` before applying anything when an applied file changed or a recorded
    migration's file is missing, and on the first failing file (earlier files stay applied).
    """
    files = discover(directory)
    result = MigrateResult(dry_run=dry_run)
    with _connect(target) as conn:

        def _notice(diag: psycopg.errors.Diagnostic) -> None:
            msg = diag.message_primary or ""
            result.notices.append(msg)
            if on_notice is not None:
                on_notice(msg)

        conn.add_notice_handler(_notice)
        try:
            with advisory_lock(conn, timeout_s=lock_timeout_s):
                if not dry_run:
                    _ensure_table(conn)
                states = _statuses(files, applied_migrations(conn))
                drift = [s for s in states if s.state in ("changed", "missing")]
                if drift:
                    lines = ", ".join(f"{s.version}_{s.name} ({s.state})" for s in drift)
                    raise MigrationError(
                        f"migration history does not match {migrations_dir(directory)}: {lines}. "
                        "Never edit an applied migration; add a new one (local DBs: bizhack db reset --yes)."
                    )
                result.pending = [s.migration for s in states if s.state == "pending" and s.migration]
                if dry_run:
                    return result
                for mig in result.pending:
                    ms = _apply(conn, mig)
                    result.applied.append(mig)
                    if on_applied is not None:
                        on_applied(mig, ms)
        finally:
            conn.remove_notice_handler(_notice)
    return result


def reset(
    target: str,
    directory: str | Path | None = None,
    *,
    migrate_after: bool = True,
    allow_remote: bool | None = None,
    on_notice: NoticeHandler | None = None,
) -> MigrateResult | None:
    """Drop the ``public`` and ``extensions`` schemas (all BizHack data!) and re-apply migrations.

    Refuses non-local hosts unless ``allow_remote`` (default: ``$BIZHACK_ALLOW_REMOTE_RESET=1``).
    """
    if allow_remote is None:
        allow_remote = os.environ.get(ALLOW_REMOTE_RESET_ENV, "").strip() == "1"
    if not allow_remote and not is_local_conninfo(target):
        raise MigrationError(
            f"refusing to reset non-local database {redact(target)} "
            f"(set {ALLOW_REMOTE_RESET_ENV}=1 to override)"
        )
    with _connect(target) as conn, advisory_lock(conn), conn.transaction():
        conn.execute("drop schema if exists public cascade")
        conn.execute("drop schema if exists extensions cascade")
        conn.execute("create schema public authorization pg_database_owner")
        conn.execute("grant usage on schema public to public")
        conn.execute(sql.SQL("comment on schema public is {}").format(sql.Literal("standard public schema")))
    if not migrate_after:
        return None
    return migrate(target, directory, on_notice=on_notice)
