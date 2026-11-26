"""S8-lite social evidence: Instagram profiles and posts (Apify apify/instagram-profile-scraper).

Usage::

    from bizhack.social import get_social_text, run_instagram, select_instagram_candidates
    org_ids = await select_instagram_candidates(campaign_id, pool)     # IG handle + no / weak verdict
    report = await run_instagram(campaign_id, org_ids, gateway, pool)  # <= 50 handles per actor run
    social = await get_social_text(org_id, pool)                       # accepted profiles only
    social.text, social.blocks                                         # verbatim, with source URLs

``build_social_evidence(profile)`` is the pure variant on an IgProfile / raw actor item, and
``match_profile(profile, OrgLinks)`` the link-graph acceptance check.
"""

from __future__ import annotations

from bizhack.social.evidence import SocialText, SocialTextBlock, blocks_text, build_social_evidence
from bizhack.social.instagram import (
    InstagramReport,
    get_social_text,
    run_instagram,
    select_instagram_candidates,
)
from bizhack.social.match import ACCEPT_SCORE, OrgLinks, ProfileMatch, match_profile, profile_phones

__all__ = [
    "ACCEPT_SCORE",
    "InstagramReport",
    "OrgLinks",
    "ProfileMatch",
    "SocialText",
    "SocialTextBlock",
    "blocks_text",
    "build_social_evidence",
    "get_social_text",
    "match_profile",
    "profile_phones",
    "run_instagram",
    "select_instagram_candidates",
]
