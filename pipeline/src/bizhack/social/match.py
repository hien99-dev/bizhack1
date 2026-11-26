"""Link-graph check: is this Instagram profile really the org's? (PLAN S8: accept only on link evidence.)

Accepted when the bio links the org's own domain, the org's website / Maps listing links the
profile, or a phone in the profile matches the org. Anything else is kept with a low score and is
not used as evidence (get_social_text filters on the score).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple
from uuid import UUID

from bizhack.gateway.adapters.instagram import IgProfile
from bizhack.normalise import find_phones, is_shared_host, site_key, to_e164

ACCEPT_SCORE = 0.5
UNVERIFIED_SCORE = 0.2
# social_profile.match_method values that mean "the org's own website / Maps listing links it".
LINKED_METHODS = frozenset(
    {"site_link", "gmaps_website", "fb_page_link", "site_links_profile", "page_signal"}
)


@dataclass(frozen=True)
class OrgLinks:
    org_id: UUID
    site_key: str | None
    has_own_domain: bool | None
    phones_e164: tuple[str, ...] = ()
    linked_handles: frozenset[str] = field(default_factory=frozenset)  # IG handles the org's pages link
    phone_region: str | None = None


class ProfileMatch(NamedTuple):
    method: str
    score: float

    @property
    def accepted(self) -> bool:
        return self.score >= ACCEPT_SCORE


def profile_phones(profile: IgProfile, region: str | None) -> list[str]:
    """E.164 phones of a profile: the explicit business phone (if the item had one) + numbers in the bio."""
    found: list[str] = []
    if profile.business_phone and (e164 := to_e164(profile.business_phone, region)):
        found.append(e164)
    found += find_phones(profile.biography, region)
    return list(dict.fromkeys(found))


def _own_site_keys(urls: Iterable[str]) -> set[str]:
    keys = set()
    for url in urls:
        key = site_key(url)
        if key and "/" not in key and not is_shared_host(key):
            keys.add(key)
    return keys


def match_profile(profile: IgProfile, org: OrgLinks) -> ProfileMatch:
    """Strongest link-graph evidence between a fetched profile and an org."""
    if not profile.found:
        return ProfileMatch("not_found", 0.0)
    if org.site_key and org.has_own_domain and org.site_key in _own_site_keys(profile.external_urls):
        return ProfileMatch("bio_links_site", 1.0)
    if profile.username in org.linked_handles:
        return ProfileMatch("site_links_profile", 0.9)
    if org.phones_e164 and set(profile_phones(profile, org.phone_region)) & set(org.phones_e164):
        return ProfileMatch("phone_match", 0.9)
    return ProfileMatch("unverified", UNVERIFIED_SCORE)
