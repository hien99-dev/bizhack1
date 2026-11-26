"""Email stage (S10): extraction, classification, patterns, verification, MX facts and tiering."""

from __future__ import annotations

from .address import split_email, to_ascii_domain
from .classify import (
    FREEMAIL_DOMAINS,
    ROLE_LOCALPARTS,
    EmailClass,
    EmailClassification,
    classify_email,
    domain_matches_org,
    is_freemail_domain,
    is_role_localpart,
)
from .extract import decode_cfemail, extract_emails, link_email_to_names, normalise_email
from .institutional import (
    SHARED_INSTITUTIONAL_DOMAINS,
    SharedInstitution,
    is_official_mailbox,
    is_org_own_host,
    is_shared_institutional,
    neispuo_code,
    shared_institution,
)
from .lexicons import GREEK_GIVEN_NAME_ALIASES
from .mx import MxInfo, MxLookupError, has_mx, lookup_mx
from .patterns import (
    PATTERNS,
    Pattern,
    can_derive,
    candidates,
    detect_name_lang,
    given_name_aliases,
    infer_pattern,
    local_part_variants,
    match_pairs,
    name_variants,
    render,
)
from .tiering import TIERS, Provenance, Tier, best_tier, contact_tier, meets_min_tier, tier_rank
from .verify import (
    EmailVerifier,
    FreemailPolicy,
    ReoonVerifier,
    VerifyRequest,
    VerifyResult,
    VerifyStatus,
    map_reoon,
)

__all__ = [
    "FREEMAIL_DOMAINS",
    "GREEK_GIVEN_NAME_ALIASES",
    "PATTERNS",
    "ROLE_LOCALPARTS",
    "SHARED_INSTITUTIONAL_DOMAINS",
    "TIERS",
    "EmailClass",
    "EmailClassification",
    "EmailVerifier",
    "FreemailPolicy",
    "MxInfo",
    "MxLookupError",
    "Pattern",
    "Provenance",
    "ReoonVerifier",
    "SharedInstitution",
    "Tier",
    "VerifyRequest",
    "VerifyResult",
    "VerifyStatus",
    "best_tier",
    "can_derive",
    "candidates",
    "classify_email",
    "contact_tier",
    "decode_cfemail",
    "detect_name_lang",
    "domain_matches_org",
    "extract_emails",
    "given_name_aliases",
    "has_mx",
    "infer_pattern",
    "is_freemail_domain",
    "is_official_mailbox",
    "is_org_own_host",
    "is_role_localpart",
    "is_shared_institutional",
    "link_email_to_names",
    "local_part_variants",
    "lookup_mx",
    "map_reoon",
    "match_pairs",
    "meets_min_tier",
    "name_variants",
    "neispuo_code",
    "normalise_email",
    "render",
    "shared_institution",
    "split_email",
    "tier_rank",
    "to_ascii_domain",
]
