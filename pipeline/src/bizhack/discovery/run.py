"""S1 discovery + S2 resolution for one campaign: area x ICP Maps sweeps -> orgs -> campaign_org."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal
from uuid import UUID

import structlog

from bizhack.compile.spec import (
    MAX_PLACES_CEILING,
    as_uuid,
    build_campaign_spec,
    discovery_plan,
    maps_language,
    resolve_areas,
)
from bizhack.countries import Area, CountryPack, get_pack
from bizhack.discovery import repo
from bizhack.discovery.candidate import OrgCandidate, candidate_from_place
from bizhack.discovery.dedupe import MatchDecision, resolve
from bizhack.gateway import BudgetExceeded, BudgetPolicy, CallContext, Capability, NoRouteAvailable
from bizhack.gateway.adapters.kaix import MapsSearchRequest, Place
from bizhack.gateway.pgconn import AsyncDB, connection

log = structlog.get_logger("bizhack.discovery")

PURPOSE = "maps"
STAGE = "S1"
MIN_PER_RUN = 20
FALLBACK_RADIUS_KM = 10.0  # location search when the actor cannot resolve the city boundary

RunStatus = Literal["ok", "fallback", "error", "budget_blocked", "skipped"]


@dataclass
class RunOutcome:
    area: str
    icp: str
    status: RunStatus
    places: int = 0
    cost_usd: float = 0.0
    run_id: str | None = None
    error: str | None = None


@dataclass
class UpsertOutcome:
    org_id: UUID
    action: str  # merge | new | branch
    method: str
    campaign_org_added: bool


@dataclass
class DiscoveryReport:
    campaign_id: UUID
    country: str
    runs: list[RunOutcome] = field(default_factory=list)
    places_seen: int = 0
    places_skipped: int = 0
    places_failed: int = 0  # S2 errors (logged; the run's dataset stays on Apify under its run id)
    orgs_created: int = 0
    orgs_merged: int = 0
    branches: int = 0
    campaign_orgs_added: int = 0
    cost_usd: float = 0.0
    stopped: str | None = None  # budget | max_places
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["campaign_id"] = str(self.campaign_id)
        return data


def search_request(
    pack: CountryPack,
    area: Area | None,
    terms: Sequence[str],
    *,
    max_results: int,
    language: str,
    include_contacts: bool = True,
    category_filters: Sequence[str] = (),
    boundary: bool = True,
    max_charge_usd: float | None = None,
) -> MapsSearchRequest:
    """Kaix request for one area: the city boundary (English name + ISO code) or, as the fallback,
    a square around '<Latin name>, <country>'. ``area=None`` searches the whole country boundary."""
    if area is None:
        area_fields: dict[str, Any] = {"country": pack.code}
    elif boundary:
        area_fields = {"country": pack.code, "city": area.en}
    else:
        area_fields = {"location": f"{area.latn}, {pack.name.en}", "radius_km": FALLBACK_RADIUS_KM}
    return MapsSearchRequest(
        search_terms=tuple(terms),
        language=language,
        max_results=max_results,
        include_contacts=include_contacts,
        category_filters=tuple(category_filters),
        max_charge_usd=max_charge_usd,
        **area_fields,
    )


def _estimate(gateway: Any, request: MapsSearchRequest, country: str) -> float:
    for entry in gateway.routes.resolve(Capability.DISCOVERY, PURPOSE, country=country):
        adapter = gateway.adapters.get(entry.adapter)
        if adapter is not None:
            return float(adapter.estimate(request, entry.params))
    return 0.0


def _fit_runs(remaining_usd: float | None, per_place_usd: float, base_usd: float, want: int) -> int:
    """Largest max_results that fits the remaining budget (0 when nothing fits)."""
    if remaining_usd is None:
        return want
    if per_place_usd <= 0:
        return want if remaining_usd >= base_usd else 0
    return max(0, min(want, math.floor((remaining_usd - base_usd) / per_place_usd)))


async def upsert_place(
    db: AsyncDB,
    campaign_id: UUID,
    cand: OrgCandidate,
    *,
    cost_share_usd: float = 0.0,
    adapter_version: str = "1",
) -> UpsertOutcome:
    """S2 for one candidate in one transaction: resolve -> org insert/merge -> source_record ->
    identifiers -> contacts -> socials -> campaign_org."""
    async with connection(db) as conn:
        await repo.lock_country(conn, cand.country)
        decision: MatchDecision = resolve(cand, await repo.find_neighbours(conn, cand))
        if decision.action == "merge" and decision.org_id is not None:
            org_id = decision.org_id
            filled = await repo.merge_org(conn, org_id, cand)
        else:
            org_id = await repo.insert_org(conn, cand, decision)
            filled = repo.filled_fields(cand)
        sr_id = await repo.insert_source_record(conn, cand, org_id, decision, adapter_version=adapter_version)
        await repo.set_provenance(conn, org_id, filled, sr_id)
        await repo.upsert_identifiers(conn, org_id, cand, sr_id, with_domain=decision.action != "branch")
        await repo.upsert_contacts(conn, org_id, cand)
        await repo.upsert_socials(conn, org_id, cand)
        added = await repo.upsert_campaign_org(
            conn,
            campaign_id,
            org_id,
            priority=cand.priority,
            stratum=f"{cand.icp_types[0]}:{cand.fit_band}",
            cost_usd=cost_share_usd,
        )
    return UpsertOutcome(org_id, decision.action, decision.method, added)


async def run_discovery(
    campaign_id: UUID | str,
    gateway: Any,
    pool: AsyncDB,
    *,
    areas: Sequence[str | Mapping[str, Any]] | None = None,
    icp_keys: Sequence[str] | None = None,
    max_places: int | None = None,
    max_places_total: int | None = None,
    max_cost_usd: float | None = None,
    budget: BudgetPolicy | None = None,
    language: str | None = None,
    include_contacts: bool = True,
    spec: Mapping[str, Any] | None = None,
) -> DiscoveryReport:
    """Sweep every area x ICP with the `discovery/maps` route and resolve the places into orgs.

    Plan, first found wins: arguments, the latest campaign_spec (feasibility.discovery), the
    campaign itself (campaign.areas free text, empty = whole country; campaign.max_places = cap
    per actor run, null = no cap). ``max_places_total`` caps the sum (runs then share the rest
    fairly); ``max_cost_usd`` caps this call's spend (default: the spec's discovery budget, 40% of
    budget_usd). Budget: ``budget`` or a campaign cap of campaign.budget_usd; every run is sized
    to what is left and passes maxTotalChargeUsd. A city boundary the actor cannot resolve is
    retried once as a location search. Stops early when the budget runs out.
    """
    cid = as_uuid(campaign_id)
    async with connection(pool) as conn:
        campaign = await repo.fetch_campaign(conn, cid)
        stored_spec = spec if spec is not None else await repo.latest_spec(conn, cid)
    if campaign is None:
        raise LookupError(f"campaign {cid} not found")
    pack = get_pack(str(campaign["country"]))
    plan = discovery_plan(stored_spec) if stored_spec else {}
    if not plan:
        plan = discovery_plan(build_campaign_spec(campaign))
    area_list: list[Area | None] = list(
        resolve_areas(pack, areas if areas is not None else plan.get("areas"))
    )
    if not area_list:
        area_list = [None]  # whole country
    icps = list(icp_keys or plan.get("icp_keys") or campaign["icp_keys"])
    per_run_cap = int(max_places or plan.get("max_places") or MAX_PLACES_CEILING)
    total_cap = max_places_total or plan.get("max_places_total")
    cost_cap = max_cost_usd if max_cost_usd is not None else plan.get("max_cost_usd")
    lang = language or plan.get("language") or maps_language(pack)
    icp_mapping = (stored_spec or {}).get("icp_mapping") or {}
    if budget is None:
        # budget_usd is NOT NULL in the schema; 0 means "spend nothing", never "uncapped".
        raw_cap = campaign.get("budget_usd")
        budget = BudgetPolicy(campaign_cap_usd=float(raw_cap)) if raw_cap is not None else BudgetPolicy()

    report = DiscoveryReport(campaign_id=cid, country=pack.code)
    jobs = [(area, icp) for area in area_list for icp in icps]
    places_left = int(total_cap) if total_cap else None
    for index, (area, icp) in enumerate(jobs):
        want = per_run_cap
        if places_left is not None:
            if places_left <= 0:
                report.stopped = "max_places"
                break
            share = math.ceil(places_left / (len(jobs) - index))
            want = min(per_run_cap, max(share, min(MIN_PER_RUN, places_left)))
        spend_left = None if cost_cap is None else float(cost_cap) - report.cost_usd
        mapping = icp_mapping.get(icp) if isinstance(icp_mapping, Mapping) else None
        terms = list((mapping or {}).get("maps_terms") or pack.maps_terms(icp))
        filters = list((mapping or {}).get("category_filters") or [])
        outcome, places = await _sweep(
            gateway, pack, area, icp, terms, filters, want, lang, include_contacts, budget, cid, spend_left
        )
        report.runs.append(outcome)
        report.cost_usd += outcome.cost_usd
        if outcome.status == "budget_blocked":
            report.stopped = "budget"
            break
        if places_left is not None:
            places_left -= len(places)
        share_usd = outcome.cost_usd / len(places) if places else 0.0
        for place in places:
            report.places_seen += 1
            if place.country_code and place.country_code != pack.code:
                report.places_skipped += 1
                continue
            try:
                cand = candidate_from_place(
                    place, pack, icp, also_icps=icps, area_key=area.key if area else None
                )
                result = await upsert_place(pool, cid, cand, cost_share_usd=share_usd)
            except Exception as exc:  # never lose a paid run to one bad record
                report.places_failed += 1
                if len(report.errors) < 20:
                    report.errors.append(
                        f"{place.place_id or place.name}: {type(exc).__name__}: {str(exc)[:200]}"
                    )
                log.warning("discovery.upsert_failed", place=place.place_id, error=type(exc).__name__)
                continue
            report.orgs_created += result.action == "new"
            report.orgs_merged += result.action == "merge"
            report.branches += result.action == "branch"
            report.campaign_orgs_added += result.campaign_org_added
    report.cost_usd = round(report.cost_usd, 6)
    log.info("discovery.done", **{k: v for k, v in report.as_dict().items() if k not in ("runs", "errors")})
    return report


async def _sweep(
    gateway: Any,
    pack: CountryPack,
    area: Area | None,
    icp: str,
    terms: list[str],
    filters: list[str],
    want: int,
    language: str,
    include_contacts: bool,
    budget: BudgetPolicy,
    campaign_id: UUID,
    spend_left: float | None = None,
) -> tuple[RunOutcome, list[Place]]:
    """One area x ICP run, sized to the remaining campaign / discovery budget; boundary search first,
    then (for a named area) a location search."""
    area_key = area.key if area is not None else pack.code.lower()
    ctx = CallContext(campaign_id=campaign_id, stage=STAGE, purpose=f"{area_key}:{icp}")
    country = pack.code.lower()

    def request(size: int, *, boundary: bool = True, charge: float | None = None) -> MapsSearchRequest:
        return search_request(
            pack, area, terms, max_results=size, language=language, include_contacts=include_contacts,
            category_filters=filters, boundary=boundary, max_charge_usd=charge,
        )  # fmt: skip

    one, two = _estimate(gateway, request(1), country), _estimate(gateway, request(2), country)
    per_place, fixed = two - one, one - (two - one)
    remaining = spend_left
    if budget.campaign_cap_usd is not None:
        left = budget.campaign_cap_usd - await gateway.ledger.spend(campaign_id=campaign_id)
        remaining = left if remaining is None else min(remaining, left)
    size = _fit_runs(remaining, per_place, fixed, want)
    if size < 1:
        return RunOutcome(area_key, icp, "budget_blocked", error="remaining budget is below one place"), []
    est = _estimate(gateway, request(size), country)
    charge = min(est * 1.5, remaining) if remaining is not None else None
    last_error: str | None = None
    failed_usd = 0.0  # cost of a failed attempt (the actor started, then could not resolve the area)
    for boundary in (True, False) if area is not None else (True,):
        try:
            result = await gateway.run(
                Capability.DISCOVERY,
                PURPOSE,
                request(size, boundary=boundary, charge=charge if charge and charge > 0 else None),
                ctx,
                country=country,
                budget=budget,
            )
        except BudgetExceeded as exc:
            return RunOutcome(area_key, icp, "budget_blocked", error=str(exc)[:300]), []
        except NoRouteAvailable as exc:
            last_error = str(exc)[:300]
            failed_usd += float(getattr(exc.__cause__, "cost_usd", None) or 0.0)
            log.warning("discovery.run_failed", area=area_key, icp=icp, boundary=boundary, detail=last_error)
            continue
        places = list(result.value or [])
        status: RunStatus = "ok" if boundary else "fallback"
        cost = result.cost_usd + failed_usd
        return RunOutcome(area_key, icp, status, len(places), cost, result.external_run_id), places
    return RunOutcome(area_key, icp, "error", cost_usd=failed_usd, error=last_error), []
