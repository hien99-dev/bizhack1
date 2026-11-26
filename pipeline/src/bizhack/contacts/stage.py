"""S10 entry point: process_contacts(campaign_id, org_ids, gateway, db).

email_pending -> lead_ready (at least one email or phone) | no_contact. MX facts are cached in
domain_fact (30 days) and looked up with dnspython (free, not ledgered). Paid verification is off by
default; with verify=True every non-free-mail address on a domain with MX goes through the gateway's
email_verify route (Reoon), under the campaign cap.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from uuid import UUID

import structlog

from bizhack.countries import get_pack
from bizhack.crawl.state import StageReport, Tx, claim, load_campaign, set_status
from bizhack.email import is_freemail_domain, lookup_mx, split_email
from bizhack.email.mx import MxInfo, MxLookupError
from bizhack.email.verify import VerifyRequest, VerifyResult
from bizhack.gateway import BudgetExceeded, BudgetPolicy, CallContext, Capability, Gateway, GatewayError
from bizhack.gateway.pgconn import AsyncDB

from . import repo
from .logic import ContactDecision, decide

log = structlog.get_logger("bizhack.contacts")

MxLookup = Callable[[str], Awaitable[MxInfo]]


async def mx_for_domains(tx: Tx, domains: Sequence[str], mx_lookup: MxLookup) -> dict[str, bool | None]:
    """domain -> has MX (None when DNS failed); fresh domain_fact rows are reused."""
    wanted = sorted({d.lower() for d in domains if d and not is_freemail_domain(d)})
    async with tx() as conn:
        known: dict[str, bool | None] = dict(await repo.domain_facts(conn, wanted))
    for domain in wanted:
        if domain in known:
            continue
        try:
            info = await mx_lookup(domain)
        except MxLookupError:
            known[domain] = None
            continue
        known[domain] = bool(info.hosts)
        async with tx() as conn:
            await repo.save_domain_fact(conn, info, is_freemail=False)
    return known


async def verify_emails(
    gateway: Gateway,
    emails: Sequence[str],
    mx: dict[str, bool | None],
    ctx: CallContext,
    budget: BudgetPolicy | None,
) -> tuple[dict[str, str], float]:
    out: dict[str, str] = {}
    cost = 0.0
    for email in emails:
        domain = split_email(email)[1]
        if is_freemail_domain(domain) or not mx.get(domain):
            continue
        try:
            res = await gateway.run(Capability.EMAIL_VERIFY, "default", VerifyRequest(email=email), ctx,
                                    budget=budget, cache_ttl=30 * 86400)  # fmt: skip
        except GatewayError as exc:
            if isinstance(exc, BudgetExceeded):
                raise
            log.info("contacts.verify_unavailable", error=type(exc).__name__)
            break
        value = res.value if isinstance(res.value, VerifyResult) else VerifyResult.model_validate(res.value)
        out[email] = value.status
        cost += res.cost_usd
    return out, cost


async def process_contacts(
    campaign_id: UUID,
    org_ids: Sequence[UUID] | None = None,
    gateway: Gateway | None = None,
    db: AsyncDB | None = None,
    *,
    mx_lookup: MxLookup | None = None,
    verify: bool = False,
    concurrency: int = 8,
    limit: int = 200,
) -> StageReport:
    if db is None:
        raise ValueError("process_contacts needs db (an AsyncConnectionPool or AsyncConnection)")
    tx = Tx(db)
    report = StageReport(stage="contacts", campaign_id=campaign_id)
    async with tx() as conn:
        campaign = await load_campaign(conn, campaign_id)
        claimed = await claim(conn, campaign_id, org_ids, ["email_pending"], "email_pending", limit=limit,
                              stale_after_s=0)  # fmt: skip
    report.claimed = len(claimed)
    pack = get_pack(campaign.country)
    lookup: MxLookup = mx_lookup or lookup_mx
    budget = campaign.budget()
    sem = asyncio.Semaphore(tx.concurrency(concurrency))
    tiers: dict[str, int] = {}

    async def one(org_id: UUID) -> None:
        async with sem:
            try:
                async with tx() as conn:
                    org = await repo.load_org(conn, org_id)
                    persons = await repo.load_persons(conn, org_id)
                    observations = await repo.load_observations(conn, org)
                domains = []
                for ob in observations:
                    if ob.channel == "email" and "@" in ob.value:
                        domains.append(ob.value.rsplit("@", 1)[1])
                mx = await mx_for_domains(tx, domains, lookup)
                verified: dict[str, str] = {}
                cost = 0.0
                if verify and gateway is not None:
                    ctx = CallContext(campaign_id=campaign_id, org_id=org_id, stage="email")
                    emails = sorted({o.value.lower() for o in observations if o.channel == "email"})
                    verified, cost = await verify_emails(gateway, emails, mx, ctx, budget)
                decisions: list[ContactDecision] = decide(
                    observations, persons, org_site_key=org["site_key"], org_name=org["name_orig"],
                    region=pack.phone_region, lang=pack.normalise_lang, mx=mx, verified=verified,
                )  # fmt: skip
                status = "lead_ready" if decisions else "no_contact"
                async with tx() as conn:
                    await repo.apply_contacts(conn, org_id, decisions)
                    await set_status(
                        conn, campaign_id, org_id, status, expect="email_pending", add_cost_usd=cost
                    )
                for d in decisions:
                    tiers[d.tier] = tiers.get(d.tier, 0) + 1
                report.count(status)
                report.cost_usd += cost
            except BudgetExceeded:
                report.budget_blocked = True
                async with tx() as conn:
                    await set_status(conn, campaign_id, org_id, "email_pending", error="BudgetExceeded",
                                     reset_attempts=False)  # fmt: skip
                report.count("email_pending", "BudgetExceeded")
            except Exception as exc:
                log.exception("contacts.org_failed", org_id=str(org_id))
                async with tx() as conn:
                    await set_status(
                        conn, campaign_id, org_id, "failed", error=f"email:{type(exc).__name__}"[:60]
                    )
                report.count("failed", type(exc).__name__)

    await asyncio.gather(*(one(o) for o in claimed))
    report.details["contact_tiers"] = tiers
    report.cost_usd = round(report.cost_usd, 6)
    return report
