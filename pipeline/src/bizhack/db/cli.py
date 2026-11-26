"""``bizhack db ...``: migrations, route seeding and demo data against ``DATABASE_URL``."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(
    help="Database: migrations, route seeding, demo data (uses DATABASE_URL).", no_args_is_help=True
)

DOTENV = Path(__file__).resolve().parents[3] / ".env"  # pipeline/.env

UrlOption = Annotated[
    str | None,
    typer.Option(
        "--database-url",
        help="Postgres URL (default: $DATABASE_URL, then pipeline/.env).",
        show_default=False,
    ),
]
DirOption = Annotated[
    Path | None,
    typer.Option("--dir", help="Migrations directory (default: <repo>/db/migrations).", show_default=False),
]


def resolve_database_url(explicit: str | None = None) -> str:
    """``explicit``, else ``$DATABASE_URL``, else DATABASE_URL from pipeline/.env."""
    for candidate in (explicit, os.environ.get("DATABASE_URL")):
        if candidate and candidate.strip():
            return candidate.strip()
    if DOTENV.is_file():
        for line in DOTENV.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key.strip() == "DATABASE_URL" and value.strip():
                return value.strip().strip("'\"")
    raise typer.BadParameter(
        "DATABASE_URL is not set (local: postgresql://bizhack:bizhack@localhost:54330/bizhack after "
        "`docker compose up -d db`)",
        param_hint="--database-url",
    )


def _fail(exc: Exception) -> typer.Exit:
    typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
    return typer.Exit(1)


@app.command()
def migrate(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="List pending migrations; apply nothing.")
    ] = False,
    database_url: UrlOption = None,
    directory: DirOption = None,
    quiet: Annotated[bool, typer.Option("--quiet", "-q", help="Hide server notices.")] = False,
) -> None:
    """Apply pending migrations in order (schema_migrations + advisory lock)."""
    from bizhack.db.migrate import MigrationError, migrations_dir, redact
    from bizhack.db.migrate import migrate as run

    url = resolve_database_url(database_url)
    typer.echo(f"database: {redact(url)}  migrations: {migrations_dir(directory)}")

    def _notice(msg: str) -> None:
        if not quiet:
            typer.secho(f"  notice: {msg}", fg=typer.colors.BRIGHT_BLACK)

    try:
        result = run(
            url,
            directory,
            dry_run=dry_run,
            on_notice=_notice,
            on_applied=lambda m, ms: typer.echo(f"  applied {m.filename} ({ms} ms)"),
        )
    except MigrationError as exc:
        raise _fail(exc) from exc
    if dry_run:
        for mig in result.pending:
            typer.echo(f"  pending {mig.filename}{'' if mig.transactional else '  [no-transaction]'}")
        typer.echo(f"{len(result.pending)} pending (dry run, nothing applied)")
    else:
        typer.echo(f"{len(result.applied)} applied; database is up to date")


@app.command()
def status(
    database_url: UrlOption = None,
    directory: DirOption = None,
    check: Annotated[bool, typer.Option("--check", help="Exit 1 unless every migration is applied.")] = False,
) -> None:
    """Show applied / pending / changed / missing migrations."""
    from bizhack.db.migrate import MigrationError, redact
    from bizhack.db.migrate import status as run

    url = resolve_database_url(database_url)
    try:
        rows = run(url, directory)
    except MigrationError as exc:
        raise _fail(exc) from exc
    typer.echo(f"database: {redact(url)}")
    colors = {"applied": typer.colors.GREEN, "pending": typer.colors.YELLOW}
    for s in rows:
        when = s.applied.applied_at.strftime("%Y-%m-%d %H:%M:%S%z") if s.applied else ""
        typer.secho(
            f"  {s.state:<8} {s.version}_{s.name:<32} {when}", fg=colors.get(s.state, typer.colors.RED)
        )
    counts = {k: sum(1 for s in rows if s.state == k) for k in ("applied", "pending", "changed", "missing")}
    typer.echo(", ".join(f"{v} {k}" for k, v in counts.items()))
    if check and (counts["pending"] or counts["changed"] or counts["missing"]):
        raise typer.Exit(1)


@app.command()
def reset(
    yes: Annotated[bool, typer.Option("--yes", help="Confirm: drop ALL data in this database.")] = False,
    no_migrate: Annotated[bool, typer.Option("--no-migrate", help="Leave the database empty.")] = False,
    database_url: UrlOption = None,
    directory: DirOption = None,
) -> None:
    """Drop the public + extensions schemas and re-migrate. Local databases only
    (BIZHACK_ALLOW_REMOTE_RESET=1 overrides)."""
    from bizhack.db.migrate import MigrationError, redact
    from bizhack.db.migrate import reset as run

    url = resolve_database_url(database_url)
    if not yes:
        typer.secho(f"refusing to reset {redact(url)} without --yes", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)
    try:
        result = run(url, directory, migrate_after=not no_migrate)
    except MigrationError as exc:
        raise _fail(exc) from exc
    applied = len(result.applied) if result else 0
    typer.echo(f"reset {redact(url)}; {applied} migrations applied")


@app.command("seed-routes")
def seed_routes(
    keep_toggles: Annotated[
        bool, typer.Option("--keep-toggles", help="Keep enabled/rank of existing rows (console edits).")
    ] = False,
    prune: Annotated[
        bool, typer.Option("--prune", help="Delete rows of seeded chains missing from the YAML.")
    ] = False,
    routes_file: Annotated[
        Path | None, typer.Option("--file", help="routes.yaml (default: gateway seed).")
    ] = None,
    database_url: UrlOption = None,
) -> None:
    """Upsert provider_route / model_route from gateway/routes.yaml."""
    import psycopg

    from bizhack.db.routes import seed_routes as run

    url = resolve_database_url(database_url)
    with psycopg.connect(url) as conn:
        result = run(conn, path=routes_file, keep_toggles=keep_toggles, prune=prune)
    typer.echo(
        f"seeded {result.provider_routes} provider routes, {result.model_routes} model routes"
        + (f"; pruned {result.pruned}" if prune else "")
    )


@app.command("seed-demo")
def seed_demo(
    reset_demo: Annotated[
        bool, typer.Option("--reset", help="Delete the demo rows first, then reload.")
    ] = False,
    database_url: UrlOption = None,
) -> None:
    """Load the small fictional demo dataset (3 campaigns, 60 orgs) for UI development."""
    import psycopg

    from bizhack.db.demo import DemoAlreadyLoaded
    from bizhack.db.demo import seed_demo as run

    url = resolve_database_url(database_url)
    try:
        with psycopg.connect(url) as conn:
            counts = run(conn, reset=reset_demo)
    except DemoAlreadyLoaded as exc:
        typer.echo(f"{exc} (use --reset to reload)")
        return
    typer.echo("demo data: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
