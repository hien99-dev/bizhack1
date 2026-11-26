"""run_campaign: the MVP campaign pipeline S0 -> S1/S2 -> S4 release -> S5 -> S6/S7 -> S8-lite -> S9 -> S10
-> S11, idempotent and resumable.

Every stage keeps its state in the database (campaign_org.status, verdicts, pages, ledger), so a
re-run continues where the last one stopped:

- S0 compiles a campaign_spec only when the campaign has none (or ``recompile``).
- S1 sweeps only the area x ICP runs not recorded as done on the current spec (``rediscover``
  forces all); S2 resolution merges places into existing orgs.
- S4 releases candidates in priority order in batches of ``batch_size`` whenever the crawl queue
  is empty, until the lead target, the budget, ``limit`` or the candidates run out.
- S5..S11 claim rows by status (compare-and-set), so nothing is processed twice.

One runner per campaign at a time (a Postgres session advisory lock); a second call returns at
once with stop_reason 'already_running'. Spend is capped by campaign.budget_usd through the
gateway's BudgetPolicy (every stage checks the ledger before a paid call); a budget stop ends the
run gracefully with campaign status 'budget_blocked'. The console's pause / cancel commands are
honoured between stages.

Final campaign status of a full run: done (lead target reached), budget_blocked, exhausted (no
candidates and nothing in flight), paused (``limit`` or ``max_rounds`` reached, daily cap, or an
error); a run stopped by the console (paused / cancelled) leaves the status alone.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import structlog
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from bizhack.campaign import repo
from bizhack.compile import compile_campaign_spec
from bizhack.compile.spec import as_uuid, build_campaign_spec, discovery_plan, resolve_areas
from bizhack.contacts import process_contacts
from bizhack.contacts.stage import MxLookup
from bizhack.countries import get_pack
from bizhack.crawl import StageReport, process_crawl
from bizhack.crawl.fetch import Fetcher
from bizhack.crawl.store import BlobStore, default_blob_store
from bizhack.discovery import repo as discovery_repo
from bizhack.discovery import run_discovery
from bizhack.gateway import Gateway
from bizhack.gateway.pgconn import connection
from bizhack.leads import process_leads
from bizhack.people import process_people
from bizhack.qualify import SOCIAL_RECHECK_STATUSES, process_qualify
from bizhack.social import run_instagram, select_instagram_candidates

log = structlog.get_logger("bizhack.campaign")

STAGES = ("compile", "discover", "release", "crawl", "qualify", "social", "people", "contacts", "leads")
STAGE_CODES = {
    "compile": "S0", "discover": "S1", "release": "S4", "crawl": "S5", "qualify": "S6/S7", "social": "S8",
    "people": "S9", "contacts": "S10", "leads": "S11",
}  # fmt: skip
DEFAULT_CONCURRENCY = {"crawl": 8, "qualify": 4, "people": 4, "contacts": 8}
DEFAULT_BATCH = 25
# stop reason -> campaign status a full run leaves behind (None = leave it alone)
FINAL_STATUS: dict[str, str | None] = {
    "target_reached": "done",
    "budget": "budget_blocked",
    "exhausted": "exhausted",
    "limit": "paused",
    "max_rounds": "paused",
    "daily_cap": "paused",
    "error": "paused",
    "stalled": None,
    "paused": None,
    "cancelled": None,
    "single_pass": None,
    "already_running": None,
}

type ProgressHook = Callable[[str, Mapping[str, Any]], None]


@dataclass
class RunConfig:
    """Knobs of one run. ``stages=None`` is a full run (every stage, looping until a stop condition);
    a subset runs those stages once, in pipeline order, and leaves the campaign status alone."""

    stages: Sequence[str] | None = None
    limit: int | None = None  # orgs released by this run (full run) / per-stage claim limit (subset)
    batch_size: int = DEFAULT_BATCH
    max_rounds: int = 200
    concurrency: Mapping[str, int] = field(default_factory=lambda: dict(DEFAULT_CONCURRENCY))
    llm_extra_terms: bool = False
    recompile: bool = False
    rediscover: bool = False
    social: bool = True  # S8-lite Instagram fetch (the social re-check of social_pending orgs always runs)
    verify_emails: bool = False  # S10 paid verification (needs REOON_API_KEY)
    manage_status: bool | None = None  # default: True for a full run
    today: date | None = None
    mx_lookup: MxLookup | None = None
    fetcher: Fetcher | None = None
    store: BlobStore | None = None
    on_progress: ProgressHook | None = None

    def __post_init__(self) -> None:
        unknown = set(self.stages or ()) - set(STAGES)
        if unknown:
            raise ValueError(f"unknown stage(s) {sorted(unknown)}; choose from {', '.join(STAGES)}")
        if self.batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        if self.limit is not None and self.limit < 1:
            raise ValueError("limit must be >= 1")

    @property
    def full(self) -> bool:
        return self.stages is None

    @property
    def manages_status(self) -> bool:
        return self.full if self.manage_status is None else self.manage_status

    def runs(self, stage: str) -> bool:
        return self.stages is None or stage in self.stages


@dataclass
class StageTotals:
    calls: int = 0
    claimed: int = 0
    statuses: dict[str, int] = field(default_factory=dict)
    errors: dict[str, int] = field(default_factory=dict)
    cost_usd: float = 0.0

    def add(self, report: StageReport) -> None:
        self.calls += 1
        self.claimed += report.claimed
        for k, v in report.statuses.items():
            self.statuses[k] = self.statuses.get(k, 0) + v
        for k, v in report.errors.items():
            self.errors[k] = self.errors.get(k, 0) + v
        self.cost_usd = round(self.cost_usd + report.cost_usd, 6)


@dataclass
class CampaignRunReport:
    campaign_id: UUID
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
    status_before: str | None = None
    status_after: str | None = None
    stop_reason: str | None = None
    error: str | None = None
    rounds: int = 0
    spec_version: int | None = None
    compiled: bool = False
    compile_warnings: list[str] = field(default_factory=list)
    discovery: list[dict[str, Any]] = field(default_factory=list)
    discovery_cost_usd: float = 0.0
    discovery_stopped: str | None = None
    universe: dict[str, Any] = field(default_factory=dict)
    released: int = 0
    reclaimed: int = 0
    stages: dict[str, StageTotals] = field(default_factory=dict)
    social: dict[str, Any] = field(default_factory=dict)
    snapshot: dict[str, Any] = field(default_factory=dict)

    def stage(self, name: str) -> StageTotals:
        return self.stages.setdefault(name, StageTotals())

    @property
    def cost_usd(self) -> float:
        """Spend of this run (discovery + stage reports + Instagram)."""
        social = float(self.social.get("cost_usd", 0.0))
        return round(self.discovery_cost_usd + sum(s.cost_usd for s in self.stages.values()) + social, 6)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["campaign_id"] = str(self.campaign_id)
        data["started_at"] = self.started_at.isoformat()
        data["finished_at"] = self.finished_at.isoformat() if self.finished_at else None
        data["cost_usd"] = self.cost_usd
        return data


class _Stop(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class CampaignRunner:
    """One run of one campaign; use ``run_campaign`` (this class only keeps the run's state)."""

    def __init__(
        self, campaign_id: UUID, db: AsyncConnectionPool[Any], gateway: Gateway | None, config: RunConfig
    ) -> None:
        self.cid = campaign_id
        self.db = db
        self.gateway = gateway
        self.cfg = config
        self.report = CampaignRunReport(campaign_id=campaign_id)
        self.social_done: set[UUID] = set()
        self.store = config.store or default_blob_store(db)
        self.concurrency = {**DEFAULT_CONCURRENCY, **dict(config.concurrency)}

    # ------------------------------------------------------------------ helpers

    async def snapshot(self) -> repo.Snapshot:
        async with connection(self.db) as conn:
            return await repo.snapshot(conn, self.cid)

    def progress(self, event: str, **data: Any) -> None:
        log.info(f"campaign.{event}", campaign_id=str(self.cid), **data)
        if self.cfg.on_progress is not None:
            self.cfg.on_progress(event, data)

    async def check_running(self) -> None:
        """Between stages of a full run: stop when the console paused or cancelled the campaign."""
        if not self.cfg.manages_status:
            return
        async with connection(self.db) as conn:
            status = await repo.get_status(conn, self.cid)
        if status == "paused":
            raise _Stop("paused")
        if status == "done":
            raise _Stop("cancelled")

    def stage_limit(self, default: int) -> int:
        return default if self.cfg.full or self.cfg.limit is None else self.cfg.limit

    # ------------------------------------------------------------------ run

    async def run(self) -> CampaignRunReport:
        started = time.monotonic()
        lock_conn = await AsyncConnection.connect(self.db.conninfo, autocommit=True)
        try:
            if not await repo.try_lock(lock_conn, self.cid):
                self.report.stop_reason = "already_running"
                snap = await self.snapshot()
                self.report.status_before = self.report.status_after = snap.status
                self.report.snapshot = snap.as_dict()
                self.progress("skipped", reason="another runner holds this campaign")
                return self.report
            try:
                await self._run_locked()
            finally:
                await repo.unlock(lock_conn, self.cid)
        finally:
            await lock_conn.close()
            self.report.finished_at = datetime.now(UTC)
        self.progress(
            "finished",
            stop_reason=self.report.stop_reason,
            status=self.report.status_after,
            rounds=self.report.rounds,
            released=self.report.released,
            cost_usd=self.report.cost_usd,
            leads_counted=self.report.snapshot.get("leads_counted"),
            seconds=round(time.monotonic() - started, 1),
        )
        return self.report

    async def _run_locked(self) -> None:
        async with connection(self.db) as conn:
            snap = await repo.snapshot(conn, self.cid)
            self.report.reclaimed = await repo.reclaim_in_progress(conn, self.cid)
        self.report.status_before = snap.status
        self.report.spec_version = snap.spec_version
        reason: str | None = None
        try:
            if self.cfg.manages_status:
                await self._start(snap)
            if self.cfg.runs("compile"):
                await self._compile()
            if self.cfg.runs("discover"):
                await self._discover()
            reason = await self._rounds()
        except _Stop as stop:
            reason = stop.reason
        except BaseException as exc:
            reason = "error"
            self.report.error = f"{type(exc).__name__}: {str(exc)[:300]}"
            log.exception("campaign.run_failed", campaign_id=str(self.cid))
            try:  # Ctrl-C / cancellation / errors pause the campaign; never mask the original error
                await self._finish(reason)
            except Exception:
                log.exception("campaign.finish_failed", campaign_id=str(self.cid))
            raise
        await self._finish(reason)

    async def _start(self, snap: repo.Snapshot) -> None:
        if snap.status == "done" and snap.target_reached:
            raise _Stop("target_reached")
        if snap.spend_usd >= snap.budget_usd:
            raise _Stop("budget")
        if snap.status != "running":
            async with connection(self.db) as conn:
                await repo.set_campaign_status(conn, self.cid, "running")
            self.progress("started", previous_status=snap.status)

    async def _finish(self, reason: str | None) -> None:
        self.report.stop_reason = reason
        status = FINAL_STATUS.get(reason or "") if self.cfg.manages_status else None
        async with connection(self.db) as conn:
            if status is not None:
                # never override a pause / cancel the console sent meanwhile
                await repo.set_campaign_status(conn, self.cid, status, expect=["running"])
            snap = await repo.snapshot(conn, self.cid)
        self.report.status_after = snap.status
        self.report.snapshot = snap.as_dict()

    # ------------------------------------------------------------------ S0

    async def _compile(self) -> None:
        async with connection(self.db) as conn:
            row = await repo.campaign_row(conn, self.cid)
            previous_runs = await repo.discovery_runs(conn, self.cid)
        if row.get("current_spec_version") and not self.cfg.recompile:
            self.report.spec_version = row["current_spec_version"]
            return
        spec = await compile_campaign_spec(
            row, self.db, gateway=self.gateway, llm_extra_terms=self.cfg.llm_extra_terms
        )
        self.report.compiled = True
        self.report.spec_version = spec.get("version")
        self.report.compile_warnings = list(spec.get("feasibility", {}).get("warnings", []))
        if previous_runs:  # sweeps of the old version still count when their search terms are unchanged
            async with connection(self.db) as conn:
                await repo.record_discovery_runs(conn, self.cid, previous_runs)
        self.progress(
            "compiled",
            version=self.report.spec_version,
            icps={k: v.get("maps_terms", [])[:4] for k, v in spec.get("icp_mapping", {}).items()},
            areas=[a.get("en") for a in spec.get("areas", [])],
            warnings=self.report.compile_warnings,
        )

    # ------------------------------------------------------------------ S1 + S2

    async def _discover(self) -> None:
        async with connection(self.db) as conn:
            campaign = await repo.campaign_row(conn, self.cid)
            spec = await discovery_repo.latest_spec(conn, self.cid)
            done = await repo.discovery_runs(conn, self.cid)
            spent = await repo.stage_spend(conn, self.cid, "S1")
            snap = await repo.snapshot(conn, self.cid)
        pack = get_pack(str(campaign["country"]))
        plan = discovery_plan(spec) if spec else {}
        if not plan:
            plan = discovery_plan(build_campaign_spec(campaign))
        areas = list(resolve_areas(pack, plan.get("areas"))) or [None]
        icps = list(plan.get("icp_keys") or campaign["icp_keys"])
        mapping = (spec or {}).get("icp_mapping") or {}
        jobs: list[tuple[str, Any, str, str]] = []
        for area in areas:
            for icp in icps:
                key = f"{area.key if area is not None else pack.code.lower()}:{icp}"
                terms = list((mapping.get(icp) or {}).get("maps_terms") or pack.maps_terms(icp))
                fp = repo.terms_fingerprint(terms)
                prev = done.get(key) or {}
                if (
                    not self.cfg.rediscover
                    and prev.get("status") in repo.RUN_DONE_STATUSES
                    and prev.get("terms") == fp
                ):
                    self.report.discovery.append(
                        {"key": key, "status": "done_before", "places": prev.get("places")}
                    )
                    continue
                jobs.append((key, area, icp, fp))
        cost_cap = plan.get("max_cost_usd")
        total_cap = plan.get("max_places_total")
        known = snap.orgs_total
        for index, (key, area, icp, fp) in enumerate(jobs):
            await self.check_running()
            max_cost = None if cost_cap is None else round(float(cost_cap) - spent, 6)
            if max_cost is not None and max_cost <= 0:
                self.report.discovery_stopped = "discovery_budget"
                break
            share = None
            if total_cap:
                left = int(total_cap) - known
                if left <= 0:
                    self.report.discovery_stopped = "max_places_total"
                    break
                share = math.ceil(left / (len(jobs) - index))
            result = await run_discovery(
                self.cid,
                self.gateway,
                self.db,
                areas=[area.model_dump()] if area is not None else [],
                icp_keys=[icp],
                max_places=plan.get("max_places"),
                max_places_total=share,
                max_cost_usd=max_cost,
                spec=spec,
            )
            run = result.runs[0] if result.runs else None
            status = run.status if run is not None else (result.stopped or "skipped")
            entry = {
                "status": status,
                "places": result.places_seen,
                "orgs_created": result.orgs_created,
                "orgs_merged": result.orgs_merged,
                "campaign_orgs_added": result.campaign_orgs_added,
                "cost_usd": result.cost_usd,
                "run_id": run.run_id if run is not None else None,
                "error": (run.error if run is not None else None)
                or (result.errors[0] if result.errors else None),
                "terms": fp,
                "at": datetime.now(UTC).isoformat(),
            }
            async with connection(self.db) as conn:
                await repo.record_discovery_runs(conn, self.cid, {key: entry})
            spent += result.cost_usd
            known += result.campaign_orgs_added
            self.report.discovery_cost_usd = round(self.report.discovery_cost_usd + result.cost_usd, 6)
            self.report.discovery.append({"key": key, **entry})
            self.progress("discovered", run=key, status=status, places=result.places_seen,
                          added=result.campaign_orgs_added, cost_usd=result.cost_usd)  # fmt: skip
            if status == "budget_blocked" or result.stopped == "budget":
                self.report.discovery_stopped = "budget"
                break
        if jobs:
            async with connection(self.db) as conn:
                self.report.universe = await repo.record_universe(conn, self.cid)

    # ------------------------------------------------------------------ S4 .. S11 rounds

    async def _rounds(self) -> str:
        if not self.cfg.full:
            await self._round(1)
            return "single_pass"
        for n in range(1, self.cfg.max_rounds + 1):
            reason = await self._round(n)
            if reason is not None:
                return reason
        return "max_rounds"

    async def _round(self, n: int) -> str | None:
        """One pass over S4..S11; returns a stop reason (full runs) or None to go on."""
        self.report.rounds = n
        snap = await self.snapshot()
        if self.cfg.full:
            if snap.status == "paused":
                return "paused"
            if snap.status == "done":
                return "cancelled" if not snap.target_reached else "target_reached"
            if snap.target_reached:
                return "target_reached"
            if snap.spend_usd >= snap.budget_usd:
                return "budget"
        work = 0
        if self.cfg.runs("release"):
            released = await self._release(snap)
            work += released
        stages: list[tuple[str, Callable[[], Any]]] = [
            ("crawl", self._crawl), ("qualify", self._qualify), ("social", self._social),
            ("people", self._people), ("contacts", self._contacts), ("leads", self._leads),
        ]  # fmt: skip
        for name, fn in stages:
            if not self.cfg.runs(name):
                continue
            await self.check_running()
            claimed, blocked = await fn()
            if name != "leads":
                work += claimed
            if blocked:
                self._round_progress(n, snap)
                return "budget" if self.cfg.full else None
        after = await self.snapshot()
        self._round_progress(n, after)
        if not self.cfg.full:
            return None
        if after.target_reached:
            return "target_reached"
        if work > 0:
            return None
        if after.candidates == 0 and after.in_flight == 0:
            return "exhausted"
        if self.cfg.limit is not None and self.report.released >= self.cfg.limit:
            return "limit"
        if after.candidates > 0 and after.daily_org_cap and after.released_today >= after.daily_org_cap:
            return "daily_cap"
        return "stalled" if after.in_flight else "exhausted"

    def _round_progress(self, n: int, snap: repo.Snapshot) -> None:
        f = snap.funnel
        self.progress(
            "round",
            round=n,
            candidates=f.get("candidate", 0),
            in_flight=snap.in_flight,
            qualified=f.get("qualified", 0)
            + f.get("people_pending", 0)
            + f.get("email_pending", 0)
            + f.get("lead_ready", 0)
            + f.get("no_contact", 0),
            rejected=f.get("rejected", 0),
            uncertain=f.get("uncertain", 0),
            parked=f.get("parked", 0),
            lead_ready=f.get("lead_ready", 0),
            leads_counted=snap.leads_counted,
            lead_target=snap.lead_target,
            spend_usd=snap.spend_usd,
            budget_usd=snap.budget_usd,
        )

    async def _release(self, snap: repo.Snapshot) -> int:
        if snap.candidates == 0:
            return 0
        want = self.cfg.batch_size - snap.funnel.get("released", 0)
        if self.cfg.limit is not None:
            want = min(want, self.cfg.limit - self.report.released)
        if snap.daily_org_cap:
            want = min(want, snap.daily_org_cap - snap.released_today)
        if want <= 0:
            return 0
        async with connection(self.db) as conn:
            released = await repo.release_candidates(conn, self.cid, want)
        self.report.released += released
        if released:
            self.progress("released", n=released, total=self.report.released)
        return released

    def _add(self, name: str, report: StageReport) -> tuple[int, bool]:
        self.report.stage(name).add(report)
        return report.claimed, report.budget_blocked

    async def _crawl(self) -> tuple[int, bool]:
        report = await process_crawl(
            self.cid, None, self.gateway, self.db, fetcher=self.cfg.fetcher, store=self.store,
            concurrency=self.concurrency["crawl"], limit=self.stage_limit(200),
        )  # fmt: skip
        return self._add("crawl", report)

    async def _qualify(self) -> tuple[int, bool]:
        report = await process_qualify(
            self.cid, None, self.gateway, self.db, store=self.store, today=self.cfg.today,
            concurrency=self.concurrency["qualify"], limit=self.stage_limit(100),
        )  # fmt: skip
        return self._add("qualify", report)

    async def _social(self) -> tuple[int, bool]:
        """S8-lite: Instagram for orgs whose website gave no / an uncertain / a no_signal verdict, then
        re-qualify them on bio + captions. Each org is re-checked once per run."""
        async with connection(self.db) as conn:
            waiting = await repo.orgs_in_status(conn, self.cid, SOCIAL_RECHECK_STATUSES)
        waiting = {o: s for o, s in waiting.items() if o not in self.social_done}
        if not waiting:
            return 0, False
        ig: list[UUID] = []
        if self.cfg.social and self.gateway is not None:
            ig = [o for o in await select_instagram_candidates(self.cid, self.db) if o in waiting]
        blocked = False
        if ig:
            result = await run_instagram(self.cid, ig, self.gateway, self.db)
            agg = self.report.social
            for k, v in result.as_dict().items():
                if isinstance(v, int | float) and not isinstance(v, bool):
                    agg[k] = round(agg.get(k, 0) + v, 6)
            if result.errors:
                agg.setdefault("errors", []).extend(result.errors[:5])
            blocked = result.stopped == "budget"
            self.progress(
                "instagram", requested=result.requested, found=result.found, accepted=result.accepted,
                posts=result.posts_stored, cost_usd=result.cost_usd,
            )  # fmt: skip
        # social_pending orgs always need the re-check (it settles them); uncertain / parked ones
        # only when Instagram may have added text
        recheck = set(ig) | {o for o, s in waiting.items() if s == "social_pending"}
        if not recheck:
            return 0, blocked
        report = await process_qualify(
            self.cid, sorted(recheck), self.gateway, self.db, store=self.store, today=self.cfg.today,
            from_statuses=SOCIAL_RECHECK_STATUSES, after_social=True, concurrency=self.concurrency["qualify"],
            limit=max(len(recheck), 1),
        )  # fmt: skip
        self.social_done |= recheck
        claimed, qblocked = self._add("social_recheck", report)
        return claimed, blocked or qblocked

    async def _people(self) -> tuple[int, bool]:
        report = await process_people(
            self.cid, None, self.gateway, self.db, store=self.store,
            concurrency=self.concurrency["people"], limit=self.stage_limit(100),
        )  # fmt: skip
        return self._add("people", report)

    async def _contacts(self) -> tuple[int, bool]:
        report = await process_contacts(
            self.cid, None, self.gateway, self.db, mx_lookup=self.cfg.mx_lookup,
            verify=self.cfg.verify_emails,
            concurrency=self.concurrency["contacts"], limit=self.stage_limit(200),
        )  # fmt: skip
        return self._add("contacts", report)

    async def _leads(self) -> tuple[int, bool]:
        report = await process_leads(self.cid, None, None, self.db)
        return self._add("leads", report)


async def run_campaign(
    campaign_id: UUID | str,
    *,
    db: AsyncConnectionPool[Any],
    gateway: Gateway | None,
    config: RunConfig | None = None,
) -> CampaignRunReport:
    """Run (or resume) one campaign end to end; see the module docstring.

    ``db`` must be a pool (stages run orgs concurrently; the run lock takes one extra connection).
    ``gateway`` is the provider gateway (bizhack.campaign.runtime.open_runtime builds one); without
    it only the free stages make progress.
    """
    if not isinstance(db, AsyncConnectionPool):
        raise TypeError("run_campaign needs an AsyncConnectionPool")
    runner = CampaignRunner(as_uuid(campaign_id), db, gateway, config or RunConfig())
    return await runner.run()
