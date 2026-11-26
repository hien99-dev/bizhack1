"""Shared pytest configuration and Postgres fixtures.

Database fixtures (marker ``db``; they skip cleanly when Docker is unavailable):

- ``pg_server``        session: ONE throwaway postgis/postgis:16-3.4 container on a random
                       127.0.0.1 port (removed at session end). ``.admin_url(dbname)``.
- ``pg_url``           session: URL of a database migrated with ``bizhack.db.migrate`` on vanilla
                       Postgres (no Supabase roles). Shared: clean up what you insert, or use
                       ``pg_conn`` / ``pg_fresh_db``.
- ``pg_url_supabase``  session: the same schema migrated where the Supabase roles anon /
                       authenticated / service_role exist (exercises the Supabase overlay).
- ``pg_conn``          function: psycopg connection to ``pg_url`` rolled back after the test.
- ``pg_fresh_db``      function: factory ``pg_fresh_db(migrated=True) -> url`` creating a private
                       database (a copy of a migrated template, or empty); dropped after the test.

Roles are cluster-wide: once ``pg_url_supabase`` ran, migrating an EMPTY ``pg_fresh_db(migrated=False)``
also applies the Supabase overlay. Copies (``migrated=True``) and ``pg_url`` always stay vanilla.

Override the image with BIZHACK_TEST_PG_IMAGE.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import psycopg
import pytest

POSTGIS_IMAGE = "postgis/postgis:16-3.4"
PASSWORD = "bizhack-test"
TEMPLATE_DB = "bizhack_tpl"
TEST_DB = "bizhack_test"
SUPABASE_DB = "bizhack_supabase"
SEARCH_PATH = '"$user", public, extensions'

# Supabase ships these roles; plain Postgres does not.
SUPABASE_ROLES_SQL = """
do $$
begin
  if not exists (select from pg_roles where rolname = 'anon') then
    create role anon nologin noinherit;
  end if;
  if not exists (select from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin noinherit;
  end if;
  if not exists (select from pg_roles where rolname = 'service_role') then
    create role service_role nologin noinherit bypassrls;
  end if;
end $$;
"""


# Provider credentials must never reach a test: the campaign runtime (bizhack.campaign.runtime) reads
# pipeline/.env unless BIZHACK_ENV_FILE says otherwise, and that file may hold live API keys.
PROVIDER_KEY_VARS = (
    "OPENROUTER_API_KEY", "APIFY_TOKEN", "REOON_API_KEY", "SERPER_API_KEY", "SCRAPECREATORS_API_KEY",
    "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD", "GOOGLE_API_KEY",
)  # fmt: skip


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs Docker for a throwaway Postgres/PostGIS container")
    os.environ["BIZHACK_ENV_FILE"] = ""  # no .env file: unit tests never see live keys
    for var in PROVIDER_KEY_VARS:
        os.environ.pop(var, None)


@dataclass
class PgServer:
    container: str
    host: str
    port: int
    user: str = "postgres"
    password: str = PASSWORD
    # MigrateResult of the vanilla template (applied before any Supabase role exists).
    template_result: Any = None
    _databases: set[str] = field(default_factory=set)

    def admin_url(self, dbname: str = "postgres") -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{dbname}"

    def admin(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.admin_url(), autocommit=True)

    def create_database(self, name: str, *, template: str = "template0") -> str:
        # template0: the postgis image preinstalls extensions into template_postgis / postgres only,
        # but template0 is guaranteed pristine. Database-level settings are not copied by templates.
        with self.admin() as conn:
            conn.execute(f'create database "{name}" template "{template}"')
            conn.execute(f'alter database "{name}" set search_path = {SEARCH_PATH}')
        self._databases.add(name)
        return self.admin_url(name)

    def drop_database(self, name: str) -> None:
        with self.admin() as conn:
            conn.execute(f'drop database if exists "{name}" with (force)')
        self._databases.discard(name)


def _docker(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=False)


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        return _docker("info", timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _wait_for_tcp(url: str, timeout: float = 120) -> None:
    # The image's init phase runs a socket-only server, so TCP success means the final server is up.
    deadline = time.monotonic() + timeout
    while True:
        try:
            with psycopg.connect(url, connect_timeout=2):
                return
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def _migrate(url: str) -> Any:
    from bizhack.db.migrate import migrate

    return migrate(url)


@pytest.fixture(scope="session")
def pg_server() -> Iterator[PgServer]:
    if not _docker_available():
        pytest.skip("docker is not available")
    image = os.environ.get("BIZHACK_TEST_PG_IMAGE") or POSTGIS_IMAGE
    if (
        _docker("image", "inspect", image).returncode != 0
        and _docker("pull", image, timeout=600).returncode != 0
    ):
        pytest.skip(f"cannot pull {image}")
    name = f"bizhack-test-pytest-{uuid.uuid4().hex[:8]}"
    run = _docker(
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "-e",
        f"POSTGRES_PASSWORD={PASSWORD}",
        "-p",
        "127.0.0.1::5432",
        "--memory",
        "512m",
        "--shm-size",
        "128m",
        image,
        "-c",
        "fsync=off",
        "-c",
        "synchronous_commit=off",
        "-c",
        "full_page_writes=off",
        timeout=180,
    )
    if run.returncode != 0:
        pytest.skip(f"cannot start {image}: {run.stderr.strip()}")
    try:
        port = int(_docker("port", name, "5432/tcp").stdout.split()[0].rsplit(":", 1)[1])
        server = PgServer(container=name, host="127.0.0.1", port=port)
        _wait_for_tcp(server.admin_url())
        # Vanilla template first: the Supabase roles are cluster-wide, so they are created later.
        server.template_result = _migrate(server.create_database(TEMPLATE_DB))
        yield server
    finally:
        _docker("rm", "-f", name, timeout=60)


@pytest.fixture(scope="session")
def pg_url(pg_server: PgServer) -> str:
    """A migrated vanilla database (copy of the template), shared by the session."""
    return pg_server.create_database(TEST_DB, template=TEMPLATE_DB)


@pytest.fixture(scope="session")
def pg_url_supabase(pg_server: PgServer, pg_url: str) -> str:
    """A database migrated from scratch with the Supabase roles present."""
    with pg_server.admin() as conn:
        conn.execute(SUPABASE_ROLES_SQL)
    url = pg_server.create_database(SUPABASE_DB)
    _migrate(url)
    return url


@pytest.fixture
def pg_conn(pg_url: str) -> Iterator[psycopg.Connection[Any]]:
    """A connection to ``pg_url`` whose work is rolled back after the test."""
    with psycopg.connect(pg_url) as conn:
        yield conn
        conn.rollback()


@pytest.fixture
def pg_fresh_db(pg_server: PgServer) -> Iterator[Callable[..., str]]:
    """Factory: ``pg_fresh_db(migrated=True)`` -> URL of a private database dropped after the test."""
    created: list[str] = []

    def _make(*, migrated: bool = True) -> str:
        name = f"t_{uuid.uuid4().hex[:12]}"
        created.append(name)
        return pg_server.create_database(name, template=TEMPLATE_DB if migrated else "template0")

    yield _make
    for name in created:
        pg_server.drop_database(name)
