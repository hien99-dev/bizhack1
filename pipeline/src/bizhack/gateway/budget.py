"""v1 spend caps: a per-campaign cap and per-provider daily caps, checked against the ledger.

Deliberately simple and non-atomic (see PLAN: atomic reservations are deferred).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

from bizhack.gateway.ledger import Ledger
from bizhack.gateway.types import BudgetExceeded, CallContext


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class BudgetPolicy:
    """Caps in USD. ``None``/missing means uncapped."""

    campaign_cap_usd: float | None = None
    provider_daily_caps: Mapping[str, float] = field(default_factory=dict)
    now: Callable[[], datetime] = _utcnow

    async def check(self, ledger: Ledger, ctx: CallContext, provider: str, est_usd: float) -> None:
        """Raise ``BudgetExceeded`` if spend so far plus ``est_usd`` would pass a cap."""
        if self.campaign_cap_usd is not None and ctx.campaign_id is not None:
            spent = await ledger.spend(campaign_id=ctx.campaign_id)
            if spent + est_usd > self.campaign_cap_usd:
                raise BudgetExceeded(
                    "campaign",
                    str(ctx.campaign_id),
                    cap_usd=self.campaign_cap_usd,
                    spent_usd=spent,
                    est_usd=est_usd,
                )
        cap = self.provider_daily_caps.get(provider)
        if cap is not None:
            day_start = self.now().astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            spent = await ledger.spend(provider=provider, since=day_start)
            if spent + est_usd > cap:
                raise BudgetExceeded(
                    "provider_daily", provider, cap_usd=cap, spent_usd=spent, est_usd=est_usd
                )
