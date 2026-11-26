"""Campaign orchestration: one runnable MVP pipeline (S0 compile -> S1 Maps discovery + S2 resolution ->
S4 release -> S5 crawl -> S6/S7 qualify -> S8-lite Instagram -> S9 people -> S10 contacts -> S11 leads).

Usage::

    from bizhack.campaign import RunConfig, open_runtime, run_campaign
    async with open_runtime() as rt:                       # pool + gateway from env / pipeline/.env
        report = await run_campaign(campaign_id, db=rt.pool, gateway=rt.gateway)
    report.stop_reason, report.status_after, report.snapshot["leads_counted"]

CLI: ``bizhack campaign create | run | status | export | list`` (bizhack.campaign.cli). The command
worker runs campaigns for the console's campaign.start / campaign.resume (bizhack.campaign.commands).
Exports resolve lazily so ``bizhack db ...`` does not import the stage packages.
"""

from __future__ import annotations

import importlib
from typing import Any

_EXPORTS = {
    "CampaignRunReport": "bizhack.campaign.runner",
    "RunConfig": "bizhack.campaign.runner",
    "STAGES": "bizhack.campaign.runner",
    "StageTotals": "bizhack.campaign.runner",
    "run_campaign": "bizhack.campaign.runner",
    "Runtime": "bizhack.campaign.runtime",
    "load_settings": "bizhack.campaign.runtime",
    "open_runtime": "bizhack.campaign.runtime",
    "resolve_database_url": "bizhack.campaign.runtime",
    "Snapshot": "bizhack.campaign.repo",
    "create_campaign": "bizhack.campaign.repo",
    "snapshot": "bizhack.campaign.repo",
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module 'bizhack.campaign' has no attribute {name!r}")
    return getattr(importlib.import_module(module), name)
