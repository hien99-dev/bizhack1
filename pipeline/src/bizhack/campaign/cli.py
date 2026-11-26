"""``bizhack campaign ...``: create, run, inspect and export a lead-gen campaign.

    bizhack campaign create --country RS --icp play_centre --icp hotel --area "Novi Sad" \\
        --condition "runs events or activities for kids or families" --target 50 --budget 3 --max-places 150
    bizhack campaign run <id> [--stage crawl --stage qualify] [--limit N]
    bizhack campaign status <id>
    bizhack campaign export <id> --out leads.csv

Database: --database-url, else $DATABASE_URL, else DATABASE_URL in pipeline/.env. Provider keys
(OPENROUTER_API_KEY, APIFY_TOKEN, REOON_API_KEY) come from the environment or pipeline/.env and are
never printed. A campaign id may be abbreviated to a unique prefix.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import structlog
import typer

app = typer.Typer(help="Campaigns: create, run (S0-S11), status, export.", no_args_is_help=True)

DEFAULT_PERSONAS = ("owner", "head", "manager", "marketing_pr", "sales", "program_events", "playroom_manager")
DEFAULT_CONDITION = "runs events or activities for kids or families"

UrlOption = Annotated[
    str | None,
    typer.Option("--database-url", help="Postgres URL (default: $DATABASE_URL, then pipeline/.env).",
                 show_default=False),
]  # fmt: skip


def configure_logging(*, verbose: bool = False, json_logs: bool = False, quiet: bool = False) -> None:
    level = logging.WARNING if quiet else (logging.DEBUG if verbose else logging.INFO)
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if json_logs
        else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="%H:%M:%S" if not json_logs else "iso"),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(sys.stderr),
        cache_logger_on_first_use=False,
    )


def _fail(message: str) -> typer.Exit:
    typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(1)


def _run[T](coro_fn: Callable[[], Awaitable[T]]) -> T:
    try:
        return asyncio.run(coro_fn())  # type: ignore[arg-type]
    except (LookupError, ValueError, RuntimeError) as exc:
        raise _fail(str(exc)) from exc


async def _pool(url: str | None, size: int | None = None) -> Any:
    from psycopg_pool import AsyncConnectionPool

    from bizhack.campaign.runtime import resolve_database_url

    pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
        resolve_database_url(url), min_size=1, max_size=size or 2, open=False, name="bizhack-cli"
    )
    await pool.open()
    return pool


async def _resolve(pool: Any, campaign: str) -> UUID:
    from bizhack.campaign import repo

    async with pool.connection() as conn:
        return await repo.resolve_campaign_id(conn, campaign)


def _money(x: float | None) -> str:
    return "-" if x is None else f"${x:,.4f}"


# --------------------------------------------------------------------------------------- create


@app.command()
def create(
    country: Annotated[str, typer.Option("--country", help="ISO country code of a country pack, e.g. RS.")],
    icp: Annotated[list[str], typer.Option("--icp", help="ICP key (repeat), e.g. play_centre, hotel.")],
    target: Annotated[int, typer.Option("--target", min=1, help="Lead target (lead_unit org = orgs).")],
    budget: Annotated[float, typer.Option("--budget", min=0.0, help="Campaign spend cap in USD.")],
    area: Annotated[
        list[str] | None,
        typer.Option("--area", help="City / municipality (repeat; any script). None = whole country."),
    ] = None,
    condition: Annotated[
        str, typer.Option("--condition", help="Qualification condition text.")
    ] = DEFAULT_CONDITION,
    max_places: Annotated[
        int | None, typer.Option("--max-places", min=1, help="Max places per area x ICP Maps run.")
    ] = None,
    name: Annotated[str | None, typer.Option("--name", help="Campaign name (default: derived).")] = None,
    persona: Annotated[
        list[str] | None,
        typer.Option("--persona", help=f"Persona key (repeat). Default: {', '.join(DEFAULT_PERSONAS)}."),
    ] = None,
    linkedin: Annotated[str, typer.Option("--linkedin", help="LinkedIn mode: off | xray | apify.")] = "off",
    recency: Annotated[
        int, typer.Option("--recency", min=1, max=60, help="Evidence recency window (months).")
    ] = 12,
    max_people: Annotated[int, typer.Option("--max-people", min=1, max=3, help="Leads per org.")] = 2,
    min_tier: Annotated[
        str | None, typer.Option("--min-tier", help="Lowest contact tier that counts (A1..D).")
    ] = None,
    lead_unit: Annotated[str, typer.Option("--lead-unit", help="org | person.")] = "org",
    daily_cap: Annotated[
        int | None, typer.Option("--daily-cap", min=1, help="Max orgs released per day.")
    ] = None,
    condition_key: Annotated[
        str | None, typer.Option("--condition-key", help="Lexicon key (default: kids_family_events).")
    ] = None,
    compile_spec: Annotated[
        bool, typer.Option("--compile/--no-compile", help="Compile the S0 spec now.")
    ] = True,
    database_url: UrlOption = None,
) -> None:
    """Create a campaign (status draft) and compile its spec (S0, templates, no LLM)."""
    from bizhack.campaign import repo
    from bizhack.compile import compile_campaign_spec
    from bizhack.countries import get_pack
    from bizhack.lexicon import default_lexicon_dir, load_icp_map

    try:
        pack = get_pack(country)
    except (KeyError, ValueError) as exc:
        raise _fail(f"unknown country {country!r}") from exc
    icps = load_icp_map(default_lexicon_dir() / "icp_nace.yaml").icps
    bad = [k for k in icp if k not in icps]
    if bad:
        raise _fail(f"unknown ICP key(s) {bad}; known: {', '.join(sorted(icps))}")
    if linkedin not in ("off", "xray", "apify"):
        raise _fail("--linkedin must be off, xray or apify")
    if lead_unit not in ("org", "person"):
        raise _fail("--lead-unit must be org or person")
    if min_tier is not None and min_tier not in repo.TIERS:
        raise _fail(f"--min-tier must be one of {', '.join(repo.TIERS)}")
    areas = list(area or [])
    label = name or f"{pack.code} {'+'.join(icp)} {', '.join(areas) or pack.name.en}".strip()

    async def main() -> tuple[UUID, dict[str, Any] | None]:
        pool = await _pool(database_url)
        try:
            async with pool.connection() as conn:
                cid = await repo.create_campaign(
                    conn, name=label, country=pack.code, icp_keys=icp, condition_text=condition,
                    lead_target=target, budget_usd=budget, areas=areas, max_places=max_places,
                    personas=list(persona or DEFAULT_PERSONAS), condition_key=condition_key,
                    lead_unit=lead_unit,
                    min_contact_tier=min_tier, recency_months=recency, linkedin_mode=linkedin,
                    max_people_per_org=max_people, daily_org_cap=daily_cap,
                )  # fmt: skip
            spec = await compile_campaign_spec(cid, pool) if compile_spec else None
            return cid, spec
        finally:
            await pool.close()

    cid, spec = _run(main)
    typer.echo(f"campaign {cid}  ({label})")
    if spec is not None:
        feas = spec.get("feasibility") or {}
        area_names = [a["en"] for a in spec.get("areas", [])] or "whole country"
        typer.echo(f"  spec v{spec.get('version')}: areas {area_names}")
        for key, m in (spec.get("icp_mapping") or {}).items():
            typer.echo(f"  {key}: maps terms {m.get('maps_terms', [])[:8]}")
        est = feas.get("est_cost_usd") or {}
        typer.echo(f"  S1 discovery estimate: ${est.get('low', 0)}-${est.get('high', 0)}")
        for w in feas.get("warnings", []):
            typer.secho(f"  note: {w}", fg=typer.colors.YELLOW)
    typer.echo(f"next: bizhack campaign run {str(cid)[:8]}")


# --------------------------------------------------------------------------------------- run


@app.command()
def run(
    campaign: Annotated[str, typer.Argument(help="Campaign id (or unique prefix).")],
    stage: Annotated[
        list[str] | None,
        typer.Option(
            "--stage",
            help="Run only these stages once: compile, discover, release, crawl, "
            "qualify, social, people, contacts, leads (repeat).",
        ),
    ] = None,  # fmt: skip
    limit: Annotated[
        int | None,
        typer.Option(
            "--limit", min=1, help="Full run: max orgs released by this run. --stage: max orgs per stage."
        ),
    ] = None,
    batch: Annotated[int, typer.Option("--batch", min=1, help="Orgs released per round.")] = 25,
    llm_terms: Annotated[
        bool, typer.Option("--llm-terms", help="S0: add LLM-suggested lexicon terms.")
    ] = False,
    recompile: Annotated[bool, typer.Option("--recompile", help="S0: compile a new spec version.")] = False,
    rediscover: Annotated[bool, typer.Option("--rediscover", help="S1: re-run every Maps sweep.")] = False,
    no_social: Annotated[bool, typer.Option("--no-social", help="Skip the S8 Instagram fetch.")] = False,
    verify_emails: Annotated[
        bool, typer.Option("--verify-emails", help="S10: paid email verification (REOON_API_KEY).")
    ] = False,
    yaml_routes: Annotated[
        bool, typer.Option("--yaml-routes", help="Use routes.yaml only (ignore the provider_route table).")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print the run report as JSON.")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    quiet: Annotated[bool, typer.Option("--quiet", "-q", help="Only warnings in the log.")] = False,
    json_logs: Annotated[
        bool, typer.Option("--json-logs", help="Structured JSON log lines on stderr.")
    ] = False,
    database_url: UrlOption = None,
) -> None:
    """Run (or resume) the campaign pipeline: S0 compile -> S1 Maps -> release -> S5..S11."""
    from bizhack.campaign.runner import RunConfig, run_campaign
    from bizhack.campaign.runtime import open_runtime

    configure_logging(verbose=verbose, json_logs=json_logs, quiet=quiet)
    try:
        config = RunConfig(
            stages=stage or None, limit=limit, batch_size=batch, llm_extra_terms=llm_terms,
            recompile=recompile,
            rediscover=rediscover, social=not no_social, verify_emails=verify_emails,
        )  # fmt: skip
    except ValueError as exc:
        raise _fail(str(exc)) from exc

    async def main() -> Any:
        async with open_runtime(database_url, db_routes=not yaml_routes) as rt:
            cid = await _resolve(rt.pool, campaign)
            return await run_campaign(cid, db=rt.pool, gateway=rt.gateway, config=config)

    report = _run(main)
    if as_json:
        typer.echo(json.dumps(report.as_dict(), default=str, ensure_ascii=False, indent=2))
        return
    snap = report.snapshot
    typer.echo(
        f"run finished: {report.stop_reason} -> status {report.status_after}; rounds {report.rounds}, "
        f"released {report.released}, run cost {_money(report.cost_usd)}"
    )
    for d in report.discovery:
        typer.echo(
            f"  S1 {d['key']}: {d['status']}, places {d.get('places')}, cost {_money(d.get('cost_usd'))}"
        )
    for name, totals in report.stages.items():
        if name == "leads":  # S11 rebuilds every lead_ready org each round: the snapshot line counts leads
            continue
        typer.echo(f"  {name}: claimed {totals.claimed} -> {totals.statuses}  cost {_money(totals.cost_usd)}")
    if report.social:
        s = report.social
        typer.echo(f"  instagram: requested {s.get('requested', 0)}, accepted {s.get('accepted', 0)}, "
                   f"posts {s.get('posts_stored', 0)}, cost {_money(s.get('cost_usd'))}")  # fmt: skip
    tiers = ", ".join(f"{t} {n}" for t, n in (snap.get("leads_by_tier") or {}).items() if n) or "none"
    typer.echo(
        f"leads counted {snap.get('leads_counted')}/{snap.get('lead_target')} "
        f"({snap.get('leads_total')} rows; {tiers}), campaign spend {_money(snap.get('spend_usd'))} "
        f"of {_money(snap.get('budget_usd'))}"
    )
    if report.error:
        raise _fail(report.error)


# --------------------------------------------------------------------------------------- status


def render_status(snap: dict[str, Any], discovery: dict[str, Any] | None = None) -> str:
    from bizhack.campaign.repo import IN_FLIGHT

    f = snap["funnel"]
    lines = [
        f"{snap['name']}  [{snap['status']}]  {snap['campaign_id']}",
        f"  orgs {snap['orgs_total']}: candidate {f.get('candidate', 0)}, in flight {snap['in_flight']}"
        + (f" (stuck {snap['stuck']})" if snap["stuck"] else ""),
    ]
    flow = [s for s in f if f[s] and s != "candidate"]
    if flow:
        lines.append("  funnel: " + ", ".join(f"{s} {f[s]}" + ("*" if s in IN_FLIGHT else "") for s in flow))
    if snap.get("verdicts"):
        lines.append("  verdicts: " + ", ".join(f"{k} {v}" for k, v in sorted(snap["verdicts"].items())))
    tiers = ", ".join(f"{t} {n}" for t, n in snap["leads_by_tier"].items() if n) or "none"
    lines.append(
        f"  leads: {snap['leads_counted']}/{snap['lead_target']} counted ({snap['lead_unit']}), "
        f"{snap['leads_total']} rows; by tier: {tiers}"
        + (f"; suppressed {snap['leads_suppressed']}" if snap["leads_suppressed"] else "")
    )
    lines.append(f"  persons: {snap['persons']}")
    cpl = snap.get("cost_per_lead_usd")
    lines.append(
        f"  spend: {_money(snap['spend_usd'])} of {_money(snap['budget_usd'])} "
        f"({snap['calls']} calls{', ' + _money(cpl) + '/lead' if cpl else ''})"
    )
    if snap.get("spend_by_stage"):
        lines.append(
            "  by stage: "
            + ", ".join(
                f"{k} {_money(v)} ({snap['calls_by_stage'].get(k, 0)})"
                for k, v in snap["spend_by_stage"].items()
            )
        )
    if snap.get("errors"):
        top = list(snap["errors"].items())[:6]
        lines.append("  last errors: " + ", ".join(f"{k} {v}" for k, v in top))
    for key, run in (discovery or {}).items():
        lines.append(
            f"  S1 {key}: {run.get('status')}, places {run.get('places')}, cost {_money(run.get('cost_usd'))}"
        )
    return "\n".join(lines)


@app.command()
def status(
    campaign: Annotated[str, typer.Argument(help="Campaign id (or unique prefix).")],
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
    database_url: UrlOption = None,
) -> None:
    """Funnel counts, verdicts, leads by tier and spend (ledger) of a campaign."""
    from bizhack.campaign import repo

    async def main() -> tuple[dict[str, Any], dict[str, Any]]:
        pool = await _pool(database_url)
        try:
            cid = await _resolve(pool, campaign)
            async with pool.connection() as conn:
                snap = await repo.snapshot(conn, cid)
                runs = await repo.discovery_runs(conn, cid)
            return snap.as_dict(), runs
        finally:
            await pool.close()

    snap, runs = _run(main)
    if as_json:
        typer.echo(json.dumps({**snap, "discovery_runs": runs}, default=str, ensure_ascii=False, indent=2))
    else:
        typer.echo(render_status(snap, runs))


# --------------------------------------------------------------------------------------- export / list


@app.command()
def export(
    campaign: Annotated[str, typer.Argument(help="Campaign id (or unique prefix).")],
    out: Annotated[Path, typer.Option("--out", help="CSV file to write (UTF-8 with BOM).")],
    min_tier: Annotated[
        str | None, typer.Option("--min-tier", help="Only leads at or above this tier.")
    ] = None,
    mark_exported: Annotated[
        bool, typer.Option("--mark-exported", help="Flip exported ready leads to status 'exported'.")
    ] = False,
    database_url: UrlOption = None,
) -> None:
    """Export the campaign's leads (best tier first) to CSV."""
    from bizhack.leads import export_leads_csv

    async def main() -> str:
        pool = await _pool(database_url)
        try:
            cid = await _resolve(pool, campaign)
            return await export_leads_csv(cid, pool, path=out, min_tier=min_tier, mark_exported=mark_exported)
        finally:
            await pool.close()

    text = _run(main)
    rows = max(0, len(list(csv.reader(io.StringIO(text)))) - 1)
    typer.echo(f"wrote {rows} lead(s) to {out}")


@app.command("list")
def list_cmd(
    limit: Annotated[int, typer.Option("--limit", min=1)] = 20,
    database_url: UrlOption = None,
) -> None:
    """Recent campaigns with status, leads and spend."""
    from bizhack.campaign import repo

    async def main() -> list[dict[str, Any]]:
        pool = await _pool(database_url)
        try:
            async with pool.connection() as conn:
                return await repo.list_campaigns(conn, limit)
        finally:
            await pool.close()

    for r in _run(main):
        typer.echo(
            f"{str(r['id'])[:8]}  {r['status']:<14} {r['country']} {r['name'][:48]:<48} "
            f"leads {r['leads_counted']}/{r['lead_target']}  spend {_money(float(r['spend_usd']))}/"
            f"{_money(float(r['budget_usd']))}"
        )
