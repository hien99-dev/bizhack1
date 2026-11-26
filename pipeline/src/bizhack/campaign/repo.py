"""SQL helpers of the campaign runner: create, funnel snapshot, release, status, run lock, S1 progress.

All functions take an open ``AsyncConnection`` (the caller owns the transaction) except where noted.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from bizhack.crawl.state import MAX_ATTEMPTS, STATUSES, fetch_all, fetch_one

type Conn = AsyncConnection[Any]

# campaign_org statuses the runner still has to move (the rest are end states for a campaign run).
IN_FLIGHT = (
    "released", "fetching", "fetched", "prefiltered", "qualifying", "social_pending", "qualified",
    "people_pending", "email_pending",
)  # fmt: skip
END_STATES = ("rejected", "uncertain", "parked", "lead_ready", "no_contact", "failed")
# In-progress statuses a crashed worker can leave behind (claimed, never finished).
IN_PROGRESS = ("fetching", "qualifying", "people_pending")
TIERS = ("A1", "A2", "B1", "B2", "C", "D")
CAMPAIGN_STATUSES = ("draft", "approved", "running", "paused", "budget_blocked", "exhausted", "done")
LIVE_LEAD_STATUSES = ("ready", "exported", "in_outreach", "replied")
RUN_DONE_STATUSES = ("ok", "fallback")


# --------------------------------------------------------------------------------------- create


async def create_campaign(
    conn: Conn,
    *,
    name: str,
    country: str,
    icp_keys: Sequence[str],
    condition_text: str,
    lead_target: int,
    budget_usd: float,
    areas: Sequence[str] = (),
    max_places: int | None = None,
    personas: Sequence[str] = (),
    condition_key: str | None = None,
    lead_unit: str = "org",
    min_contact_tier: str | None = None,
    recency_months: int = 12,
    linkedin_mode: str = "off",
    max_people_per_org: int = 2,
    daily_org_cap: int | None = None,
    levers: Mapping[str, Any] | None = None,
    status: str = "draft",
) -> UUID:
    """Insert a campaign row and return its id (no spec yet: see bizhack.compile)."""
    cur = await conn.execute(
        """
        insert into campaign (name, country, icp_keys, condition_text, condition_key, personas, lead_target,
                              lead_unit, min_contact_tier, budget_usd, recency_months, linkedin_mode,
                              max_people_per_org, daily_org_cap, areas, max_places, levers, status)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        returning id
        """,
        (
            name, country.upper(), list(dict.fromkeys(icp_keys)), condition_text, condition_key,
            Jsonb(list(dict.fromkeys(personas))), lead_target, lead_unit, min_contact_tier, budget_usd,
            recency_months, linkedin_mode, max_people_per_org, daily_org_cap, list(areas), max_places,
            Jsonb(dict(levers or {})), status,
        ),
    )  # fmt: skip
    row = await cur.fetchone()
    assert row is not None
    return row[0]


async def resolve_campaign_id(conn: Conn, text: str) -> UUID:
    """A full campaign id, or a unique id prefix (as printed by ``campaign list``)."""
    text = text.strip().lower()
    try:
        return UUID(text)
    except ValueError:
        pass
    if len(text) < 4:
        raise LookupError("give at least 4 characters of the campaign id")
    rows = await fetch_all(conn, "select id from campaign where id::text like %s limit 2", (f"{text}%",))
    if not rows:
        raise LookupError(f"no campaign id starts with {text!r}")
    if len(rows) > 1:
        raise LookupError(f"campaign id prefix {text!r} is ambiguous")
    return rows[0]["id"]


async def list_campaigns(conn: Conn, limit: int = 50) -> list[dict[str, Any]]:
    return await fetch_all(
        conn,
        """
        select c.id, c.name, c.country, c.status, c.icp_keys, c.areas, c.lead_target, c.budget_usd,
               (select count(*) from lead l where l.campaign_id = c.id and l.counted) as leads_counted,
               (select coalesce(sum(coalesce(pc.actual_usd, pc.est_usd)), 0) from provider_call pc
                 where pc.campaign_id = c.id) as spend_usd,
               c.created_at
        from campaign c order by c.created_at desc limit %s
        """,
        (limit,),
    )


# --------------------------------------------------------------------------------------- snapshot


@dataclass
class Snapshot:
    """Funnel, leads and spend of one campaign at one moment (what ``campaign status`` prints)."""

    campaign_id: UUID
    name: str
    country: str
    status: str
    lead_target: int
    lead_unit: str
    budget_usd: float
    daily_org_cap: int | None
    spec_version: int | None
    funnel: dict[str, int] = field(default_factory=dict)
    stuck: int = 0  # in-flight rows that used up their attempts (never claimed again)
    errors: dict[str, int] = field(default_factory=dict)  # last_error_class counts
    leads_total: int = 0
    leads_counted: int = 0
    leads_suppressed: int = 0
    leads_by_tier: dict[str, int] = field(default_factory=dict)
    spend_usd: float = 0.0
    calls: int = 0
    spend_by_stage: dict[str, float] = field(default_factory=dict)
    calls_by_stage: dict[str, int] = field(default_factory=dict)
    verdicts: dict[str, int] = field(default_factory=dict)
    persons: int = 0
    released_today: int = 0
    last_call_at: datetime | None = None

    @property
    def orgs_total(self) -> int:
        return sum(self.funnel.values())

    @property
    def candidates(self) -> int:
        return self.funnel.get("candidate", 0)

    @property
    def in_flight(self) -> int:
        return max(0, sum(self.funnel.get(s, 0) for s in IN_FLIGHT) - self.stuck)

    @property
    def budget_left_usd(self) -> float:
        return round(self.budget_usd - self.spend_usd, 6)

    @property
    def target_reached(self) -> bool:
        return self.leads_counted >= self.lead_target

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["campaign_id"] = str(self.campaign_id)
        data["last_call_at"] = self.last_call_at.isoformat() if self.last_call_at else None
        data.update(
            orgs_total=self.orgs_total,
            in_flight=self.in_flight,
            budget_left_usd=self.budget_left_usd,
            cost_per_lead_usd=(round(self.spend_usd / self.leads_counted, 4) if self.leads_counted else None),
        )
        return data


async def snapshot(conn: Conn, campaign_id: UUID) -> Snapshot:
    camp = await fetch_one(
        conn,
        """
        select id, name, country, status, lead_target, lead_unit, budget_usd, daily_org_cap,
               current_spec_version
        from campaign where id = %s
        """,
        (campaign_id,),
    )
    if camp is None:
        raise LookupError(f"campaign {campaign_id} not found")
    snap = Snapshot(
        campaign_id=camp["id"], name=camp["name"], country=camp["country"], status=camp["status"],
        lead_target=int(camp["lead_target"]), lead_unit=camp["lead_unit"],
        budget_usd=float(camp["budget_usd"]),
        daily_org_cap=camp["daily_org_cap"], spec_version=camp["current_spec_version"],
        funnel={s: 0 for s in STATUSES}, leads_by_tier={t: 0 for t in TIERS},
    )  # fmt: skip
    for row in await fetch_all(
        conn,
        """
        select status, count(*) as n,
               count(*) filter (where attempts >= %s) as stuck,
               count(*) filter (where released_at >= date_trunc('day', now())) as today
        from campaign_org where campaign_id = %s group by status
        """,
        (MAX_ATTEMPTS, campaign_id),
    ):
        snap.funnel[row["status"]] = int(row["n"])
        if row["status"] in IN_FLIGHT:
            snap.stuck += int(row["stuck"])
        snap.released_today += int(row["today"])
    for row in await fetch_all(
        conn,
        """
        select last_error_class as e, count(*) as n from campaign_org
        where campaign_id = %s and last_error_class is not null group by 1 order by 2 desc
        """,
        (campaign_id,),
    ):
        snap.errors[row["e"]] = int(row["n"])
    for row in await fetch_all(
        conn,
        """
        select tier, status, count(*) as n, count(*) filter (where counted) as counted
        from lead where campaign_id = %s group by tier, status
        """,
        (campaign_id,),
    ):
        n = int(row["n"])
        snap.leads_total += n
        if row["status"] == "suppressed":
            snap.leads_suppressed += n
            continue
        if row["status"] in LIVE_LEAD_STATUSES:
            snap.leads_by_tier[row["tier"]] = snap.leads_by_tier.get(row["tier"], 0) + n
            snap.leads_counted += int(row["counted"])
    for row in await fetch_all(
        conn,
        """
        select coalesce(stage, '-') as stage, coalesce(sum(coalesce(actual_usd, est_usd)), 0)::float8 as usd,
               count(*) as n, max(ts) as last
        from provider_call where campaign_id = %s group by 1 order by 1
        """,
        (campaign_id,),
    ):
        snap.spend_by_stage[row["stage"]] = round(float(row["usd"]), 6)
        snap.calls_by_stage[row["stage"]] = int(row["n"])
        snap.spend_usd += float(row["usd"])
        snap.calls += int(row["n"])
        if row["last"] is not None and (snap.last_call_at is None or row["last"] > snap.last_call_at):
            snap.last_call_at = row["last"]
    snap.spend_usd = round(snap.spend_usd, 6)
    for row in await fetch_all(
        conn,
        """
        select v.verdict, count(*) as n from campaign_org co join verdict v on v.id = co.verdict_id
        where co.campaign_id = %s group by 1
        """,
        (campaign_id,),
    ):
        snap.verdicts[row["verdict"]] = int(row["n"])
    row = await fetch_one(
        conn,
        """
        select count(*) as n from person p
        where p.org_id in (select org_id from campaign_org where campaign_id = %s)
        """,
        (campaign_id,),
    )
    snap.persons = int(row["n"]) if row else 0
    return snap


async def orgs_in_status(conn: Conn, campaign_id: UUID, statuses: Sequence[str]) -> dict[UUID, str]:
    rows = await fetch_all(
        conn,
        "select org_id, status from campaign_org where campaign_id = %s and status = any(%s::text[])",
        (campaign_id, list(statuses)),
    )
    return {r["org_id"]: r["status"] for r in rows}


# --------------------------------------------------------------------------------------- release / status


async def release_candidates(conn: Conn, campaign_id: UUID, n: int) -> int:
    """S4 simple batch: the ``n`` best candidates (priority desc) become 'released' as wave k+1."""
    if n <= 0:
        return 0
    cur = await conn.execute(
        """
        with wave as (
          select coalesce(max(wave_no), 0) + 1 as k from campaign_org where campaign_id = %(c)s
        ), picked as (
          select id from campaign_org
          where campaign_id = %(c)s and status = 'candidate'
          order by priority desc, created_at, id
          limit %(n)s
          for update skip locked
        )
        update campaign_org co
        set status = 'released', released_at = now(), attempts = 0, wave_no = (select k from wave)
        from picked where co.id = picked.id
        """,
        {"c": campaign_id, "n": n},
    )
    return cur.rowcount


async def get_status(conn: Conn, campaign_id: UUID) -> str:
    row = await fetch_one(conn, "select status from campaign where id = %s", (campaign_id,))
    if row is None:
        raise LookupError(f"campaign {campaign_id} not found")
    return str(row["status"])


async def set_campaign_status(
    conn: Conn, campaign_id: UUID, status: str, *, expect: Sequence[str] | None = None
) -> bool:
    """Set campaign.status (compare-and-set on ``expect``); False when the campaign moved on."""
    if status not in CAMPAIGN_STATUSES:
        raise ValueError(f"unknown campaign status {status!r}")
    cur = await conn.execute(
        "update campaign set status = %s where id = %s and (%s::text[] is null or status = any(%s::text[]))",
        (status, campaign_id, list(expect) if expect else None, list(expect) if expect else None),
    )
    return cur.rowcount > 0


async def reclaim_in_progress(conn: Conn, campaign_id: UUID) -> int:
    """Make rows a crashed run left in an in-progress status claimable again (attempts = 0), and give
    orgs re-queued by a budget stop their attempts back. Call it only while holding the run lock."""
    cur = await conn.execute(
        """
        update campaign_org set attempts = 0
        where campaign_id = %s and attempts > 0
          and ((status = any(%s::text[]) and attempts < %s) or last_error_class = 'BudgetExceeded')
        """,
        (campaign_id, list(IN_PROGRESS), MAX_ATTEMPTS),
    )
    return cur.rowcount


# --------------------------------------------------------------------------------------- run lock


def lock_key(campaign_id: UUID) -> str:
    return f"bizhack:campaign_run:{campaign_id}"


async def try_lock(conn: Conn, campaign_id: UUID) -> bool:
    """Session advisory lock: one runner per campaign (hold ``conn`` open for the run)."""
    cur = await conn.execute("select pg_try_advisory_lock(hashtextextended(%s, 0))", (lock_key(campaign_id),))
    row = await cur.fetchone()
    return bool(row and row[0])


async def unlock(conn: Conn, campaign_id: UUID) -> None:
    await conn.execute("select pg_advisory_unlock(hashtextextended(%s, 0))", (lock_key(campaign_id),))


# --------------------------------------------------------------------------------------- S1 progress


def terms_fingerprint(terms: Sequence[str]) -> str:
    return hashlib.sha1("|".join(terms).encode("utf-8")).hexdigest()[:12]


async def discovery_runs(conn: Conn, campaign_id: UUID) -> dict[str, dict[str, Any]]:
    """S1 sweeps recorded on the current spec: {'<area_key>:<icp>': {status, places, cost_usd, ...}}.

    The ledger keeps only the route purpose, so the runner records which area x ICP sweeps finished
    in campaign_spec.feasibility.discovery.runs_done (S1 output next to the S1 plan)."""
    row = await fetch_one(
        conn,
        """
        select s.feasibility #> '{discovery,runs_done}' as runs
        from campaign c join campaign_spec s on s.campaign_id = c.id and s.version = c.current_spec_version
        where c.id = %s
        """,
        (campaign_id,),
    )
    runs = row["runs"] if row else None
    return dict(runs) if isinstance(runs, Mapping) else {}


async def record_discovery_runs(conn: Conn, campaign_id: UUID, runs: Mapping[str, Mapping[str, Any]]) -> bool:
    """Merge sweep outcomes into the current spec's runs_done; False when there is no spec."""
    if not runs:
        return False
    cur = await conn.execute(
        """
        update campaign_spec s
        set feasibility = jsonb_set(
          case when jsonb_typeof(s.feasibility -> 'discovery') = 'object' then s.feasibility
               else jsonb_set(s.feasibility, '{discovery}', '{}'::jsonb, true) end,
          '{discovery,runs_done}',
          coalesce(s.feasibility #> '{discovery,runs_done}', '{}'::jsonb) || %s::jsonb, true)
        from campaign c
        where c.id = %s and s.campaign_id = c.id and s.version = c.current_spec_version
        """,
        (Jsonb({k: dict(v) for k, v in runs.items()}), campaign_id),
    )
    return cur.rowcount > 0


async def record_universe(conn: Conn, campaign_id: UUID) -> dict[str, Any]:
    """After S1: write the real universe size / per-ICP counts / website share into the spec's
    feasibility block (S0 leaves them 0 = 'not sized yet')."""
    rows = await fetch_all(
        conn,
        """
        select coalesce(split_part(co.stratum, ':', 1), o.icp_types[1], '?') as icp, count(*) as n,
               count(*) filter (where o.website_url is not null) as web
        from campaign_org co join org o on o.id = co.org_id
        where co.campaign_id = %s group by 1 order by 2 desc
        """,
        (campaign_id,),
    )
    total = sum(int(r["n"]) for r in rows)
    web = sum(int(r["web"]) for r in rows)
    sized = {
        "universe_size": total,
        "by_icp": [{"icp_key": r["icp"], "count": int(r["n"])} for r in rows],
        "with_website_share": round(web / total, 3) if total else 0,
    }
    await conn.execute(
        """
        update campaign_spec s set feasibility = s.feasibility || %s::jsonb
        from campaign c
        where c.id = %s and s.campaign_id = c.id and s.version = c.current_spec_version
        """,
        (Jsonb(sized), campaign_id),
    )
    return sized


async def stage_spend(conn: Conn, campaign_id: UUID, stage: str) -> float:
    row = await fetch_one(
        conn,
        "select coalesce(sum(coalesce(actual_usd, est_usd)), 0)::float8 as usd from provider_call "
        "where campaign_id = %s and stage = %s",
        (campaign_id, stage),
    )
    return float(row["usd"]) if row else 0.0


async def campaign_row(conn: Conn, campaign_id: UUID) -> dict[str, Any]:
    cur = await conn.execute("select to_jsonb(c) from campaign c where c.id = %s", (campaign_id,))
    row = await cur.fetchone()
    if row is None:
        raise LookupError(f"campaign {campaign_id} not found")
    return dict(row[0])
