"""S1 discovery (live Google Maps via the kaix Apify actor) and S2 resolution into orgs.

Usage::

    from bizhack.discovery import run_discovery
    report = await run_discovery(campaign_id, gateway, pool, areas=["novi_sad"], max_places=100)
    report.as_dict()   # runs, places_seen, orgs_created / merged / branches, cost_usd, stopped

Pure parts for tests and other sources: ``candidate_from_place`` (Place -> OrgCandidate with
name keys, site_key, E.164 phones, contacts, social links, ICP fit and prior priority) and
``resolve`` (merge / branch / new decision against neighbouring orgs).
"""

from __future__ import annotations

from bizhack.discovery.candidate import (
    DEFAULT_PRIOR_WEIGHTS,
    LICENCE,
    ContactCandidate,
    OrgCandidate,
    SocialLink,
    candidate_from_place,
    fit_band,
    icp_fit,
    prior_priority,
)
from bizhack.discovery.dedupe import (
    MATCH_RADIUS_M,
    NAME_SIMILARITY_MIN,
    ExistingOrg,
    MatchDecision,
    haversine_m,
    name_similarity,
    resolve,
)
from bizhack.discovery.run import DiscoveryReport, RunOutcome, run_discovery, search_request, upsert_place

__all__ = [
    "DEFAULT_PRIOR_WEIGHTS",
    "LICENCE",
    "MATCH_RADIUS_M",
    "NAME_SIMILARITY_MIN",
    "ContactCandidate",
    "DiscoveryReport",
    "ExistingOrg",
    "MatchDecision",
    "OrgCandidate",
    "RunOutcome",
    "SocialLink",
    "candidate_from_place",
    "fit_band",
    "haversine_m",
    "icp_fit",
    "name_similarity",
    "prior_priority",
    "resolve",
    "run_discovery",
    "search_request",
    "upsert_place",
]
