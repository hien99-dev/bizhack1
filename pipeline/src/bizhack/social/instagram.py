"""S8-lite: fetch Instagram profiles + latest posts for orgs, verify them on link-graph evidence, store."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import structlog

from bizhack.gateway import BudgetExceeded, BudgetPolicy, CallContext, Capability, NoRouteAvailable
from bizhack.gateway.adapters.instagram import MAX_USERNAMES, IgProfile, IgProfileRequest
from bizhack.gateway.pgconn import AsyncDB, connection
from bizhack.social import repo
from bizhack.social.evidence import (
    DEFAULT_MAX_POSTS,
    SocialText,
    SocialTextBlock,
    build_social_evidence,
)
from bizhack.social.match import ACCEPT_SCORE, match_profile

log = structlog.get_logger("bizhack.social")

PURPOSE = "instagram"
STAGE = "S8"
SKIP_METHODS = frozenset({"ambiguous_shared", "not_found"})


@dataclass
class InstagramReport:
    campaign_id: UUID | None
    requested: int = 0
    found: int = 0
    not_found: int = 0
    missing: int = 0  # asked for, but the actor returned nothing for the handle
    accepted: int = 0
    unverified: int = 0
    posts_stored: int = 0
    contacts_added: int = 0
    skipped_fresh: int = 0
    skipped_ambiguous: int = 0
    runs: int = 0
    cost_usd: float = 0.0
    stopped: str | None = None
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["campaign_id"] = str(self.campaign_id) if self.campaign_id else None
        return data


def _chunks(items: list[str], size: int) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


async def run_instagram(
    campaign_id: UUID | str | None,
    org_ids: Iterable[UUID | str],
    gateway: Any,
    pool: AsyncDB,
    *,
    batch_size: int = MAX_USERNAMES,
    refresh_days: int = 30,
    ttl_days: int = 90,
    budget: BudgetPolicy | None = None,
    force: bool = False,
) -> InstagramReport:
    """Fetch the Instagram profiles linked to ``org_ids`` (social_profile rows) in runs of at most
    ``batch_size`` (<= 50) handles, check each against its org (bio links the domain, the org's
    site links the handle, or a phone matches), and store profile, posts and accepted contacts.

    Handles fetched within ``refresh_days`` and handles marked ambiguous / not found are skipped
    unless ``force``. Budget: ``budget`` or the campaign cap (campaign.budget_usd).
    """
    cid = UUID(str(campaign_id)) if campaign_id else None
    ids = list(dict.fromkeys(UUID(str(o)) for o in org_ids))
    report = InstagramReport(campaign_id=cid)
    async with connection(pool) as conn:
        targets = await repo.load_targets(conn, ids)
        cap = await repo.campaign_budget(conn, cid) if cid else None
    if budget is None:
        budget = BudgetPolicy(campaign_cap_usd=cap) if cap is not None else BudgetPolicy()
    fresh_after = datetime.now(UTC) - timedelta(days=refresh_days)
    by_handle: dict[str, list[tuple[repo.OrgTarget, repo.ProfileRow]]] = {}
    for target in targets:
        for row in target.profiles:
            if not force and (row.match_method or "") in SKIP_METHODS:
                report.skipped_ambiguous += 1
                continue
            if not force and row.fetched_at is not None and row.fetched_at > fresh_after:
                report.skipped_fresh += 1
                continue
            by_handle.setdefault(row.handle, []).append((target, row))
    handles = list(by_handle)
    report.requested = len(handles)
    country = targets[0].country.lower() if targets else None
    for batch in _chunks(handles, max(1, min(batch_size, MAX_USERNAMES))):
        ctx = CallContext(campaign_id=cid, stage=STAGE, purpose=f"instagram:{len(batch)}")
        try:
            result = await gateway.run(
                Capability.SOCIAL_PROFILE,
                PURPOSE,
                IgProfileRequest(usernames=tuple(batch)),
                ctx,
                country=country,
                budget=budget,
            )
        except BudgetExceeded as exc:
            report.stopped = "budget"
            report.errors.append(str(exc)[:300])
            break
        except NoRouteAvailable as exc:
            report.errors.append(str(exc)[:300])
            continue
        report.runs += 1
        report.cost_usd += result.cost_usd
        profiles: dict[str, IgProfile] = {p.username: p for p in result.value or []}
        share = result.cost_usd / len(batch) if batch else 0.0
        for handle in batch:
            profile = profiles.get(handle)
            if profile is None:
                report.missing += 1
                continue
            report.found += profile.found
            report.not_found += not profile.found
            for target, row in by_handle[handle]:
                match = match_profile(profile, target.links)
                if profile.found:
                    report.accepted += match.accepted
                    report.unverified += not match.accepted
                try:
                    async with connection(pool) as conn:
                        stats = await repo.store_profile(
                            conn,
                            target,
                            row,
                            profile,
                            match,
                            ttl_days=ttl_days,
                            campaign_id=cid,
                            cost_share_usd=share / len(by_handle[handle]),
                        )
                except Exception as exc:  # one bad record must not lose the rest of a paid batch
                    report.errors.append(f"{handle}: {type(exc).__name__}: {str(exc)[:200]}")
                    log.warning("social.store_failed", handle=handle, error=type(exc).__name__)
                    continue
                report.posts_stored += stats["posts"]
                report.contacts_added += stats["contacts"]
    report.cost_usd = round(report.cost_usd, 6)
    log.info("social.instagram_done", **{k: v for k, v in report.as_dict().items() if k != "errors"})
    return report


async def select_instagram_candidates(
    campaign_id: UUID | str, pool: AsyncDB, *, limit: int | None = None
) -> list[UUID]:
    """Org ids worth an Instagram fetch: an IG handle and no verdict yet, or uncertain / no_signal."""
    async with connection(pool) as conn:
        return await repo.instagram_candidates(conn, UUID(str(campaign_id)), limit=limit)


def _blocks_from_rows(profile: Mapping[str, Any]) -> list[SocialTextBlock]:
    payload = profile.get("payload") or {}
    handle = profile["handle"]
    url = profile.get("url") or f"https://www.instagram.com/{handle}/"
    title = " · ".join(
        x for x in (f"@{handle}", payload.get("fullName"), payload.get("businessCategoryName")) if x
    )
    blocks: list[SocialTextBlock] = []
    bio = (payload.get("biography") or "").strip()
    if bio:
        blocks.append(SocialTextBlock("bio", "instagram", handle, url, bio, None, title))
    for post in profile.get("posts") or []:
        text = (post.get("text_masked") or "").strip()
        if text:
            blocks.append(
                SocialTextBlock(
                    "post",
                    "instagram",
                    handle,
                    post["url"],
                    text,
                    post.get("posted_at"),
                    title,
                    post.get("ocr_masked"),
                )
            )
    return blocks


async def get_social_text(
    org_id: UUID | str,
    pool: AsyncDB,
    *,
    min_match_score: float = ACCEPT_SCORE,
    max_posts: int = DEFAULT_MAX_POSTS,
) -> SocialText:
    """Stored social evidence of an org for S7 / S9: bio + latest captions of every Instagram
    profile that passed the link-graph check (match_score >= ``min_match_score``), newest first.

    ``SocialText.blocks`` keep verbatim texts with their source URL and date; ``.text`` is the
    prompt-ready concatenation. Empty when nothing was fetched or nothing was accepted.
    """
    oid = UUID(str(org_id))
    async with connection(pool) as conn:
        rows = await repo.social_blocks(conn, oid, min_match_score=min_match_score, max_posts=max_posts)
    blocks = [b for row in rows for b in _blocks_from_rows(row)]
    score = max((float(r["match_score"] or 0) for r in rows), default=None)
    return SocialText(oid, blocks, score)


__all__ = [
    "InstagramReport",
    "build_social_evidence",
    "get_social_text",
    "run_instagram",
    "select_instagram_candidates",
]
