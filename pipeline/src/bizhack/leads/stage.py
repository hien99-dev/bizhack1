"""S11 entry points: process_leads (lead rows for lead_ready orgs) and export_leads_csv.

Idempotent: re-running upserts the same (campaign, org, person) rows and drops picks that no
longer win. Suppressed orgs/contacts (suppression table) get status 'suppressed'. The org stays in
'lead_ready'; the lead row carries the outcome.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog

from bizhack.crawl.state import StageReport, Tx, fetch_all, load_campaign
from bizhack.gateway.pgconn import AsyncDB

from . import repo
from .logic import choose_leads, counted, counted_flags

log = structlog.get_logger("bizhack.leads")


async def process_leads(
    campaign_id: UUID,
    org_ids: Sequence[UUID] | None = None,
    gateway: Any = None,
    db: AsyncDB | None = None,
    *,
    limit: int = 1000,
) -> StageReport:
    """Build leads for the campaign's lead_ready orgs (`gateway` unused: no external calls)."""
    if db is None:
        raise ValueError("process_leads needs db (an AsyncConnectionPool or AsyncConnection)")
    tx = Tx(db)
    report = StageReport(stage="leads", campaign_id=campaign_id)
    async with tx() as conn:
        campaign = await load_campaign(conn, campaign_id)
        rows = await fetch_all(
            conn,
            """
            select org_id from campaign_org
            where campaign_id = %s and status = 'lead_ready'
              and (%s::uuid[] is null or org_id = any(%s::uuid[]))
            order by priority desc limit %s
            """,
            (campaign_id, list(org_ids) if org_ids is not None else None,
             list(org_ids) if org_ids is not None else None, limit),
        )  # fmt: skip
    report.claimed = len(rows)
    tiers: dict[str, int] = {}
    for row in rows:
        org_id = row["org_id"]
        try:
            async with tx() as conn:
                persons, contacts, confidence = await repo.load_inputs(conn, campaign_id, org_id)
                picks = choose_leads(
                    persons, contacts, personas=campaign.personas, max_people=campaign.max_people_per_org,
                    confidence=confidence,
                )  # fmt: skip
                values = [c.value for c in contacts]
                status = "suppressed" if await repo.suppressed(conn, org_id, values) else "ready"
                await repo.save_leads(
                    conn, campaign_id, org_id, picks, status=status,
                    counted_fn=lambda t: counted(t, campaign.min_contact_tier),
                    counted_flags=counted_flags(picks, campaign.min_contact_tier, campaign.lead_unit),
                )  # fmt: skip
            for p in picks:
                tiers[p.tier] = tiers.get(p.tier, 0) + 1
            report.count("lead_ready" if picks else "no_lead")
        except Exception as exc:
            log.exception("leads.org_failed", org_id=str(org_id))
            report.count("failed", type(exc).__name__)
    report.details["lead_tiers"] = tiers
    return report


def rows_to_csv(rows: Sequence[dict[str, Any]], columns: Sequence[str] = repo.EXPORT_COLUMNS) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(columns), extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for r in rows:
        out = {}
        for col in columns:
            value = r.get(col)
            if isinstance(value, float):
                value = f"{value:.2f}"
            out[col] = "" if value is None else value
        writer.writerow(out)
    return buf.getvalue()


async def export_leads_csv(
    campaign_id: UUID,
    db: AsyncDB,
    *,
    path: str | Path | None = None,
    min_tier: str | None = None,
    mark_exported: bool = False,
) -> str:
    """CSV of the campaign's leads (best tier first). Writes `path` (UTF-8 with BOM, so Excel shows
    Cyrillic correctly) when given; always returns the CSV text. `mark_exported` flips ready leads
    to 'exported'."""
    tx = Tx(db)
    async with tx() as conn:
        rows = await repo.export_rows(conn, campaign_id, min_tier=min_tier)
        if mark_exported and rows:
            await repo.mark_exported(conn, [r["lead_id"] for r in rows])
    text = rows_to_csv(rows)
    if path is not None:
        Path(path).write_text(text, encoding="utf-8-sig")
    return text
