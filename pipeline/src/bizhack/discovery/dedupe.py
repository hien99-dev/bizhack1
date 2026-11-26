"""S2 entity resolution for discovered places (pure decision logic; the repository fetches neighbours).

Keys, strongest first:
1. Google ``PLACE_ID`` / ``GMAPS_CID`` identifiers (golden keys).
2. ``site_key`` of an own domain (never shared hosts or social pages): within ``MATCH_RADIUS_M``
   (or without coordinates) it is the same org; farther away it is a chain branch, created as its
   own ``org_kind='location'`` org under the chain's root.
3. E.164 phone, only with corroboration: within the radius (or, without coordinates, a similar
   name). The same phone and name far apart is a chain branch. Shared phones never merge alone.
4. Folded name (org_name_key: legal forms stripped, Cyrillic/Latin folded) within the radius.
Name alone never merges: without coordinates a name match is ignored.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from rapidfuzz import fuzz

from bizhack.discovery.candidate import OrgCandidate
from bizhack.normalise import org_name_key

MATCH_RADIUS_M = 150.0
NAME_SIMILARITY_MIN = 88.0  # name_similarity() on org_name_key keys, 0..100

Action = Literal["merge", "new", "branch"]


@dataclass(frozen=True)
class ExistingOrg:
    id: UUID
    name_orig: str
    country: str
    site_key: str | None = None
    has_own_domain: bool | None = None
    phones_e164: tuple[str, ...] = ()
    lat: float | None = None
    lng: float | None = None
    parent_org_id: UUID | None = None
    org_kind: str = "legal_entity"
    identifiers: frozenset[tuple[str, str]] = field(default_factory=frozenset)

    @property
    def root_id(self) -> UUID:
        return self.parent_org_id or self.id


@dataclass(frozen=True)
class MatchDecision:
    action: Action
    org_id: UUID | None  # merge target, or the chain root for a branch
    method: str
    score: float
    distance_m: float | None = None


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres."""
    r = 6_371_008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _distance(cand: OrgCandidate, org: ExistingOrg) -> float | None:
    if None in (cand.lat, cand.lng, org.lat, org.lng):
        return None
    return haversine_m(cand.lat, cand.lng, org.lat, org.lng)  # type: ignore[arg-type]


def name_similarity(cand: OrgCandidate, other_name: str) -> float:
    """0..100 similarity of the legal-form-free folded keys (Cyrillic/Latin twins score 100).

    token_sort_ratio (order-insensitive, extra words cost), plus: an acronym match is 100 and a
    name whose 2+ words all appear in the other scores 92. A one-word name ('Igraonica') never
    matches a longer one by containment.
    """
    other = org_name_key(other_name, cand.country)
    a, b = cand.match_key, other.key
    if not a or not b:
        return 0.0
    if a == b or a in other.acronyms or b in cand.acronym_keys:
        return 100.0
    score = float(fuzz.token_sort_ratio(a, b))
    ta, tb = a.split(), b.split()
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(short) >= 2 and set(short) <= set(long_):
        score = max(score, 92.0)
    return score


_RANK = {"place_id": 0, "cid": 1, "site_key": 2, "phone": 3, "name_geo": 4}


def resolve(
    cand: OrgCandidate,
    existing: Sequence[ExistingOrg],
    *,
    radius_m: float = MATCH_RADIUS_M,
    min_similarity: float = NAME_SIMILARITY_MIN,
) -> MatchDecision:
    """Decide whether a candidate merges into an existing org, branches off a chain, or is new."""
    options: list[tuple[int, float, MatchDecision]] = []
    branch_of: tuple[float, ExistingOrg] | None = None
    for org in existing:
        if org.country != cand.country:
            continue
        dist = _distance(cand, org)
        near = dist is not None and dist <= radius_m
        if cand.place_id and ("PLACE_ID", cand.place_id) in org.identifiers:
            options.append((_RANK["place_id"], 0.0, MatchDecision("merge", org.id, "place_id", 1.0, dist)))
            continue
        if cand.cid and ("GMAPS_CID", cand.cid) in org.identifiers:
            options.append((_RANK["cid"], 0.0, MatchDecision("merge", org.id, "cid", 1.0, dist)))
            continue
        if cand.has_own_domain and org.has_own_domain and cand.site_key and cand.site_key == org.site_key:
            if dist is None or near:
                method = "site_key+geo" if near else "site_key"
                options.append(
                    (_RANK["site_key"], dist or 0.0, MatchDecision("merge", org.id, method, 0.95, dist))
                )
                continue
            if branch_of is None or (dist or 0.0) < branch_of[0]:
                branch_of = (dist or 0.0, org)
        sim: float | None = None
        if cand.phones_e164 and set(cand.phones_e164) & set(org.phones_e164):
            sim = name_similarity(cand, org.name_orig)
            if near or (dist is None and sim >= min_similarity):
                method = "phone+geo" if near else "phone+name"
                options.append(
                    (_RANK["phone"], dist or 0.0, MatchDecision("merge", org.id, method, 0.9, dist))
                )
                continue
            if sim >= min_similarity and (branch_of is None or (dist or 0.0) < branch_of[0]):
                branch_of = (dist or 0.0, org)  # same phone + name far away: a branch, never a merge
        if near:
            sim = name_similarity(cand, org.name_orig) if sim is None else sim
            if sim >= min_similarity:
                options.append(
                    (
                        _RANK["name_geo"],
                        -sim,
                        MatchDecision("merge", org.id, "name+geo", round(sim / 100, 3), dist),
                    )
                )
    if options:
        return min(options, key=lambda o: (o[0], o[1]))[2]
    if branch_of is not None:
        dist, org = branch_of
        method = "chain:site_key" if cand.site_key and cand.site_key == org.site_key else "chain:phone+name"
        return MatchDecision("branch", org.root_id, method, 0.8, dist)
    return MatchDecision("new", None, "new", 1.0)
