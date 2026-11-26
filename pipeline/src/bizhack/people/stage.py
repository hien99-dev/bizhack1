"""S9 entry point: process_people(campaign_id, org_ids, gateway, db).

qualified -> people_pending -> email_pending. Text without any decision-maker title costs nothing
(no LLM call). An LLM failure still moves the org on (last_error_class people:<error>) so
org-level contacts can make a lead; the campaign cap re-queues the org as 'qualified' and stops.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from uuid import UUID

import structlog

from bizhack.countries import get_pack
from bizhack.crawl.state import StageReport, Tx, claim, load_campaign, set_status
from bizhack.crawl.store import BlobStore, default_blob_store
from bizhack.gateway import BudgetExceeded, BudgetPolicy, CallContext, Capability, Gateway, GatewayError
from bizhack.gateway.adapters.openrouter import LLMRequest
from bizhack.gateway.pgconn import AsyncDB
from bizhack.lexicon import PersonaPack
from bizhack.qualify.bundle import OrgContext, Source
from bizhack.qualify.prompt import PromptTemplate, load_prompt
from bizhack.qualify.repo import load_org_context, load_sources

from . import repo
from .extract import PersonCandidate, default_personas, people_sections, postprocess, render_bundle
from .schema import PeopleOut

log = structlog.get_logger("bizhack.people")

PROMPT_NAME = "people_v1"
ROUTE = "extract_people"
LLM_CACHE_TTL_S = 30 * 86400


@dataclass
class PeopleOutcome:
    people: list[PersonCandidate] = field(default_factory=list)
    llm_called: bool = False
    cost_usd: float = 0.0
    model_id: str | None = None


async def extract_people(
    org: OrgContext,
    sources: Sequence[Source],
    *,
    gateway: Gateway | None,
    pack: PersonaPack | None = None,
    ctx: CallContext | None = None,
    budget: BudgetPolicy | None = None,
    template: PromptTemplate | None = None,
    cache_ttl_s: float | None = LLM_CACHE_TTL_S,
) -> PeopleOutcome:
    """Named people of one org from its sources (no DB). Raises BudgetExceeded / GatewayError."""
    pack = pack or default_personas()
    sections = people_sections(sources, pack, org.country)
    if not sections:
        return PeopleOutcome()
    if gateway is None:
        raise ValueError("extract_people needs a gateway when there is text to read")
    template = template or load_prompt(PROMPT_NAME)
    messages = template.render(org=org.header(), bundle=render_bundle(sections))
    req = LLMRequest(messages=messages, schema_model=PeopleOut, schema_name="people")
    res = await gateway.run(
        Capability.LLM, ROUTE, req, ctx or CallContext(org_id=org.org_id, stage="people"),
        country=org.country, cache_ttl=cache_ttl_s, budget=budget,
    )  # fmt: skip
    out = res.value if isinstance(res.value, PeopleOut) else PeopleOut.model_validate(res.value)
    lang = get_pack(org.country).normalise_lang
    people = postprocess(
        out, [s for s, _ in sections], country=org.country, pack=pack, org_name=org.name, lang=lang
    )
    model = res.route_key.split(":", 1)[1] if ":" in res.route_key else res.route_key
    return PeopleOutcome(people=people, llm_called=True, cost_usd=res.cost_usd, model_id=model)


async def process_people(
    campaign_id: UUID,
    org_ids: Sequence[UUID] | None = None,
    gateway: Gateway | None = None,
    db: AsyncDB | None = None,
    *,
    store: BlobStore | None = None,
    pack: PersonaPack | None = None,
    concurrency: int = 4,
    limit: int = 100,
    cache_ttl_s: float | None = LLM_CACHE_TTL_S,
) -> StageReport:
    if db is None:
        raise ValueError("process_people needs db (an AsyncConnectionPool or AsyncConnection)")
    tx = Tx(db)
    report = StageReport(stage="people", campaign_id=campaign_id)
    async with tx() as conn:
        campaign = await load_campaign(conn, campaign_id)
        claimed = await claim(conn, campaign_id, org_ids, ["qualified"], "people_pending", limit=limit)
    report.claimed = len(claimed)
    store = store or default_blob_store(db)
    pack = pack or default_personas()
    template = load_prompt(PROMPT_NAME)
    budget = campaign.budget()
    sem = asyncio.Semaphore(tx.concurrency(concurrency))
    blocked = asyncio.Event()
    found = 0

    async def one(org_id: UUID) -> None:
        nonlocal found
        async with sem:
            if blocked.is_set():
                async with tx() as conn:
                    await set_status(conn, campaign_id, org_id, "qualified", expect="people_pending",
                                     error="BudgetExceeded", reset_attempts=False)  # fmt: skip
                report.count("qualified", "BudgetExceeded")
                return
            error: str | None = None
            outcome = PeopleOutcome()
            try:
                async with tx() as conn:
                    org = await load_org_context(conn, campaign, org_id)
                    sources = await load_sources(conn, store, org_id, include_social=False)
                    sources += await repo.load_social_bios(conn, org_id)
                ctx = CallContext(campaign_id=campaign_id, org_id=org_id, stage="people")
                outcome = await extract_people(
                    org, sources, gateway=gateway, pack=pack, ctx=ctx, budget=budget, template=template,
                    cache_ttl_s=cache_ttl_s,
                )  # fmt: skip
            except BudgetExceeded:
                blocked.set()
                report.budget_blocked = True
                async with tx() as conn:
                    await set_status(conn, campaign_id, org_id, "qualified", expect="people_pending",
                                     error="BudgetExceeded", reset_attempts=False)  # fmt: skip
                report.count("qualified", "BudgetExceeded")
                return
            except GatewayError as exc:
                log.warning("people.llm_failed", org_id=str(org_id), error=type(exc).__name__)
                error = f"people:{type(exc).__name__}"[:60]
            except Exception as exc:
                log.exception("people.org_failed", org_id=str(org_id))
                error = f"people:{type(exc).__name__}"[:60]
            async with tx() as conn:
                for cand in outcome.people:
                    await repo.upsert_person(conn, org_id, campaign_id, cand)
                await set_status(conn, campaign_id, org_id, "email_pending", expect="people_pending",
                                 error=error, add_cost_usd=outcome.cost_usd)  # fmt: skip
            found += len(outcome.people)
            report.count("email_pending", error)
            report.cost_usd += outcome.cost_usd

    await asyncio.gather(*(one(o) for o in claimed))
    report.details["people"] = found
    report.cost_usd = round(report.cost_usd, 6)
    return report
