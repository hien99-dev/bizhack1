"""Run the S5 -> S11 chain for one campaign (MVP driver; a worker can call the stages one by one).

``social`` is an optional async callable ``(campaign_id, gateway, db) -> StageReport | None`` for
S8 (Instagram), run between qualify and people to store posts/bios; the chain then re-qualifies the
social_pending / uncertain / parked orgs with the accepted social text (after_social=True).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from bizhack.contacts import process_contacts
from bizhack.crawl import StageReport, process_crawl
from bizhack.gateway import Gateway
from bizhack.gateway.pgconn import AsyncDB
from bizhack.people import process_people
from bizhack.qualify import SOCIAL_RECHECK_STATUSES, process_qualify

from .stage import process_leads

SocialStage = Callable[[UUID, Gateway | None, AsyncDB], Awaitable[StageReport | None]]


async def run_chain(
    campaign_id: UUID,
    *,
    db: AsyncDB,
    gateway: Gateway | None,
    social: SocialStage | None = None,
    batch: int = 200,
    max_rounds: int = 50,
    crawl_opts: dict[str, Any] | None = None,
    qualify_opts: dict[str, Any] | None = None,
    contacts_opts: dict[str, Any] | None = None,
) -> list[Any]:
    """Repeat S5..S11 in batches until a round moves no org through crawl/qualify/people or a stage
    hits the campaign budget. Returns every stage report (StageReport; the social hook's own type)."""
    reports: list[Any] = []
    for _ in range(max_rounds):
        crawl = await process_crawl(campaign_id, None, gateway, db, limit=batch, **(crawl_opts or {}))
        qualify = await process_qualify(campaign_id, None, gateway, db, limit=batch, **(qualify_opts or {}))
        round_reports: list[Any] = [crawl, qualify]
        if social is not None:
            if (r := await social(campaign_id, gateway, db)) is not None:
                round_reports.append(r)
            round_reports.append(
                await process_qualify(
                    campaign_id, None, gateway, db, limit=batch, from_statuses=SOCIAL_RECHECK_STATUSES,
                    after_social=True, **(qualify_opts or {}),
                )
            )  # fmt: skip
        people = await process_people(campaign_id, None, gateway, db, limit=batch)
        round_reports += [
            people,
            await process_contacts(campaign_id, None, gateway, db, limit=batch, **(contacts_opts or {})),
            await process_leads(campaign_id, None, gateway, db),
        ]
        reports += round_reports
        # progress = orgs that moved through S5/S7/S9; the social re-check re-claims settled orgs
        work = crawl.claimed + qualify.claimed + people.claimed
        if work == 0 or any(getattr(r, "budget_blocked", False) for r in round_reports):
            break
    return reports
