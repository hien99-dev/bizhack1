"""S6 + S7 entry points.

``qualify_sources`` is the DB-free core (prefilter -> bundle -> LLM -> verify -> escalate) and is
what the social stage (S8) reuses on Instagram bio/captions. ``process_qualify`` is the batch entry
point: fetched | prefiltered -> qualifying -> qualified | rejected | uncertain | parked |
social_pending (band none and the org has a social profile: S8 decides). Band strong/weak always
goes to the LLM; band none without social -> a no_signal verdict without any LLM call.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import structlog

from bizhack.crawl.state import StageReport, Tx, claim, load_campaign, set_status
from bizhack.crawl.store import BlobStore, default_blob_store
from bizhack.gateway import BudgetExceeded, BudgetPolicy, CallContext, Capability, Gateway, GatewayError
from bizhack.gateway.adapters.openrouter import LLMRequest
from bizhack.gateway.pgconn import AsyncDB
from bizhack.lexicon import CompiledCondition, ConditionMatcher

from . import repo
from .bundle import DEFAULT_MAX_CHARS, Bundle, OrgContext, Source, build_bundle, prefilter
from .decide import Decision, finalize, no_signal_decision, window_start
from .prompt import PromptTemplate, load_prompt
from .schema import QualifyOut

log = structlog.get_logger("bizhack.qualify")

PROMPT_NAME = "qualify_v2"
PREFILTER_VERSION = "prefilter_v1"
ROUTE_PRIMARY = "qualify"
ROUTE_ESCALATE = "qualify_escalate"
LLM_CACHE_TTL_S = 30 * 86400
SOCIAL_RECHECK_STATUSES = ("social_pending", "uncertain", "parked")


@dataclass
class QualifyOutcome:
    route: str  # llm | no_signal | social
    bundle: Bundle
    decision: Decision | None = None
    prompt_version: str = PREFILTER_VERSION
    model_id: str | None = None
    escalated: bool = False
    cost_usd: float = 0.0
    llm_calls: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.route == "social":
            return "social_pending"
        assert self.decision is not None
        return self.decision.status


def _model_id(route_key: str) -> str:
    return route_key.split(":", 1)[1] if ":" in route_key else route_key


def render_messages(
    template: PromptTemplate,
    bundle: Bundle,
    *,
    condition_text: str,
    icp: str,
    today: date,
    recency_months: int,
) -> list[dict[str, str]]:
    return template.render(
        condition=condition_text.strip(),
        icp=icp,
        today=today.isoformat(),
        recency_months=recency_months,
        window_start=window_start(today, recency_months).isoformat(),
        bundle=bundle.text,
    )


async def _call(
    gateway: Gateway,
    purpose: str,
    messages: list[dict[str, str]],
    ctx: CallContext,
    *,
    country: str | None,
    budget: BudgetPolicy | None,
    cache_ttl_s: float | None,
) -> tuple[QualifyOut, float, str]:
    req = LLMRequest(
        messages=messages,
        schema_model=QualifyOut,
        schema_name="qualify_verdict",
    )
    res = await gateway.run(
        Capability.LLM, purpose, req, ctx, country=country, cache_ttl=cache_ttl_s, budget=budget
    )
    value = res.value if isinstance(res.value, QualifyOut) else QualifyOut.model_validate(res.value)
    return value, res.cost_usd, _model_id(res.route_key)


async def qualify_sources(
    org: OrgContext,
    sources: Sequence[Source],
    *,
    matcher: ConditionMatcher,
    gateway: Gateway | None,
    condition_text: str,
    recency_months: int = 12,
    today: date | None = None,
    ctx: CallContext | None = None,
    budget: BudgetPolicy | None = None,
    template: PromptTemplate | None = None,
    escalate: bool = True,
    cache_ttl_s: float | None = LLM_CACHE_TTL_S,
    max_chars: int = DEFAULT_MAX_CHARS,
    social_next: bool | None = None,
) -> QualifyOutcome:
    """Prefilter, bundle, LLM-qualify and verify one org's sources (no DB access).

    Band none -> route 'social' when `social_next` (default: org.has_social and no social
    source given yet), else a no_signal decision. Raises BudgetExceeded (campaign cap) and
    GatewayError (NoRouteAvailable ...) from the primary call; escalation failures keep the
    primary decision.
    """
    today = today or datetime.now(UTC).date()
    matches = prefilter(sources, matcher)
    bundle = build_bundle(org, matches, max_chars=max_chars)
    if bundle.band == "none" or not bundle.sources:
        if social_next is None:
            social_next = org.has_social and not any(s.channel in ("ig", "fb") for s in sources)
        if social_next:
            return QualifyOutcome(route="social", bundle=bundle)
        reason = "no_text" if not matches else "no_prefilter_hits"
        return QualifyOutcome(route="no_signal", bundle=bundle, decision=no_signal_decision(reason))
    if gateway is None:
        raise ValueError("qualify_sources needs a gateway for band strong/weak")

    template = template or load_prompt(PROMPT_NAME)
    messages = render_messages(
        template, bundle, condition_text=condition_text, icp=org.icp_label or org.icp or "organisation",
        today=today, recency_months=recency_months,
    )  # fmt: skip
    ctx = ctx or CallContext(org_id=org.org_id, stage="qualify")
    out, cost, model_id = await _call(
        gateway, ROUTE_PRIMARY, messages, ctx, country=org.country, budget=budget, cache_ttl_s=cache_ttl_s
    )
    decision = finalize(out, bundle.sources, today=today, recency_months=recency_months)
    outcome = QualifyOutcome(
        route="llm", bundle=bundle, decision=decision, prompt_version=template.version, model_id=model_id,
        cost_usd=cost, llm_calls=1,
    )  # fmt: skip
    if escalate and decision.needs_escalation:
        try:
            out2, cost2, model2 = await _call(
                gateway,
                ROUTE_ESCALATE,
                messages,
                ctx,
                country=org.country,
                budget=budget,
                cache_ttl_s=cache_ttl_s,
            )
        except BudgetExceeded:
            outcome.notes.append("escalation_budget_blocked")
        except GatewayError as exc:
            outcome.notes.append(f"escalation_failed:{type(exc).__name__}")
        else:
            outcome.decision = finalize(out2, bundle.sources, today=today, recency_months=recency_months)
            outcome.model_id, outcome.escalated = model2, True
            outcome.cost_usd += cost2
            outcome.llm_calls += 1
    return outcome


def campaign_matcher(campaign: Any) -> tuple[ConditionMatcher, str, CompiledCondition]:
    """(matcher, verdict condition_key, compiled lexicon) for a campaign."""
    compiled = repo.compiled_condition(campaign)
    return ConditionMatcher(compiled), repo.condition_key_for(campaign, compiled), compiled


async def process_qualify(
    campaign_id: UUID,
    org_ids: Sequence[UUID] | None = None,
    gateway: Gateway | None = None,
    db: AsyncDB | None = None,
    *,
    store: BlobStore | None = None,
    today: date | None = None,
    from_statuses: Sequence[str] = ("fetched", "prefiltered"),
    concurrency: int = 4,
    limit: int = 100,
    escalate: bool = True,
    cache_ttl_s: float | None = LLM_CACHE_TTL_S,
    template: PromptTemplate | None = None,
    after_social: bool = False,
) -> StageReport:
    """Qualify claimed orgs. Stops spending at the campaign cap (orgs go back to 'prefiltered'
    with last_error_class BudgetExceeded); route failures re-queue the org for a later try.

    After S8 stored posts/bios, re-run it with ``from_statuses=SOCIAL_RECHECK_STATUSES,
    after_social=True``: accepted IG text joins the bundle, and band none now ends in no_signal
    instead of going back to social_pending. Unchanged evidence reuses the stored verdict."""
    if db is None:
        raise ValueError("process_qualify needs db (an AsyncConnectionPool or AsyncConnection)")
    tx = Tx(db)
    report = StageReport(stage="qualify", campaign_id=campaign_id)
    today = today or datetime.now(UTC).date()
    template = template or load_prompt(PROMPT_NAME)
    async with tx() as conn:
        campaign = await load_campaign(conn, campaign_id)
        matcher, condition_key, cond = campaign_matcher(campaign)
        await repo.ensure_condition(conn, campaign, cond, condition_key)
        claimed = await claim(conn, campaign_id, org_ids, list(from_statuses), "qualifying", limit=limit)
    report.claimed = len(claimed)
    store = store or default_blob_store(db)
    budget = campaign.budget()
    sem = asyncio.Semaphore(tx.concurrency(concurrency))
    blocked = asyncio.Event()

    async def requeue(org_id: UUID, error: str, band: str | None = None) -> None:
        async with tx() as conn:
            await set_status(conn, campaign_id, org_id, "prefiltered", expect="qualifying", error=error,
                             prefilter_band=band, reset_attempts=False)  # fmt: skip
        report.count("prefiltered", error)

    async def one(org_id: UUID) -> None:
        async with sem:
            if blocked.is_set():
                await requeue(org_id, "BudgetExceeded")
                return
            band: str | None = None
            try:
                async with tx() as conn:
                    org = await repo.load_org_context(conn, campaign, org_id)
                    sources = await repo.load_sources(conn, store, org_id)
                ctx = CallContext(campaign_id=campaign_id, org_id=org_id, stage="qualify")
                matches = prefilter(sources, matcher)
                bundle = build_bundle(org, matches)
                band = bundle.band
                if bundle.band != "none":
                    async with tx() as conn:
                        found = await repo.find_verdict(conn, org_id, condition_key, bundle.evidence_hash,
                                                        template.version)  # fmt: skip
                    if found is not None:
                        status = {"yes": "qualified", "no": "rejected", "uncertain": "uncertain"}.get(
                            found["verdict"], "parked"
                        )
                        async with tx() as conn:
                            await set_status(conn, campaign_id, org_id, status, expect="qualifying",
                                             prefilter_band=band, verdict_id=found["id"])  # fmt: skip
                        report.count(status)
                        report.details["reused"] = report.details.get("reused", 0) + 1
                        return
                outcome = await qualify_sources(
                    org, sources, matcher=matcher, gateway=gateway, condition_text=campaign.condition_text,
                    recency_months=campaign.recency_months, today=today, ctx=ctx, budget=budget,
                    template=template, escalate=escalate, cache_ttl_s=cache_ttl_s,
                    social_next=False if after_social else None,
                )  # fmt: skip
            except BudgetExceeded:
                blocked.set()
                report.budget_blocked = True
                await requeue(org_id, "BudgetExceeded", band)
                return
            except GatewayError as exc:
                log.warning("qualify.llm_failed", org_id=str(org_id), error=type(exc).__name__)
                await requeue(org_id, type(exc).__name__[:60], band)
                return
            except Exception as exc:
                log.exception("qualify.org_failed", org_id=str(org_id))
                async with tx() as conn:
                    await set_status(conn, campaign_id, org_id, "failed", error=type(exc).__name__[:60])
                report.count("failed", type(exc).__name__)
                return

            verdict_id = None
            async with tx() as conn:
                if outcome.decision is not None:
                    verdict_id = await repo.save_verdict(
                        conn, org_id, condition_key, outcome.bundle.evidence_hash, outcome.prompt_version,
                        outcome.decision, model_id=outcome.model_id, escalated=outcome.escalated,
                        cost_usd=outcome.cost_usd,
                    )  # fmt: skip
                await set_status(
                    conn, campaign_id, org_id, outcome.status, expect="qualifying",
                    add_cost_usd=outcome.cost_usd, prefilter_band=outcome.bundle.band, verdict_id=verdict_id,
                )  # fmt: skip
            report.count(outcome.status)
            report.cost_usd += outcome.cost_usd
            if outcome.escalated:
                report.details["escalated"] = report.details.get("escalated", 0) + 1

    await asyncio.gather(*(one(o) for o in claimed))
    report.cost_usd = round(report.cost_usd, 6)
    return report
