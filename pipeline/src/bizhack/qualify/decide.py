"""S7 post-processing (pure): verify quotes, apply the evidence rules, decide on escalation.

Rules: every quote must verify against its source text (lexicon.verify_quote: Cyrillic/Latin and
diacritics folded, fuzzy >= 90); unverified quotes are dropped. YES needs at least one verified
quote, and if every dated piece of evidence is older than the recency window it becomes UNCERTAIN.
Escalate (route qualify_escalate) when confidence is in [0.4, 0.75] or any quote failed.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from bizhack.crawl.extract import canonical_url
from bizhack.lexicon import match_key, verify_quote

from .bundle import Source
from .schema import QualifyOut, Verdict

ESCALATE_RANGE = (0.4, 0.75)
MIN_QUOTE_CHARS = 8
MAX_EVIDENCE = 6
STATUS_FOR_VERDICT: dict[str, str] = {
    "yes": "qualified",
    "no": "rejected",
    "uncertain": "uncertain",
    "no_signal": "parked",
}


@dataclass(frozen=True)
class VerifiedEvidence:
    url: str
    channel: str
    quote_orig: str
    quote_en: str | None
    event_date: date | None
    score: float
    page_id: UUID | None = None


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    confidence: float | None
    audience: tuple[str, ...] = ()
    event_types: tuple[str, ...] = ()
    last_event_date: date | None = None
    rationale: str = ""
    evidence: tuple[VerifiedEvidence, ...] = ()
    dropped_quotes: int = 0
    evidence_tier: str | None = None  # A = dated within the window, B = undated / older
    needs_escalation: bool = False
    notes: tuple[str, ...] = ()

    @property
    def status(self) -> str:
        return STATUS_FOR_VERDICT[self.verdict]


def parse_day(value: str | None, *, today: date) -> date | None:
    """YYYY-MM-DD (or a longer ISO string) within 2000-01-01 .. today + 2 years, else None."""
    if not value or not isinstance(value, str):
        return None
    try:
        d = date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None
    return d if date(2000, 1, 1) <= d <= today + timedelta(days=730) else None


def window_start(today: date, recency_months: int) -> date:
    return today - timedelta(days=math.ceil(recency_months * 30.44))


def _candidates(url: str, sources: Sequence[Source]) -> list[Source]:
    try:
        key = canonical_url(url)
    except ValueError:
        key = ""
    first = [s for s in sources if canonical_url(s.url) == key]
    return first + [s for s in sources if s not in first]


def verify_evidence(
    out: QualifyOut, sources: Sequence[Source], *, today: date
) -> tuple[list[VerifiedEvidence], int]:
    """Verified quotes (deduplicated, in model order) and the number dropped."""
    kept: list[VerifiedEvidence] = []
    seen: set[str] = set()
    dropped = 0
    for ev in out.evidence[:MAX_EVIDENCE]:
        quote = " ".join((ev.quote_orig or "").split())
        key = match_key(quote)
        if len(quote) < MIN_QUOTE_CHARS or not key:
            dropped += 1
            continue
        if key in seen:
            continue
        hit: tuple[Source, float] | None = None
        for src in _candidates(ev.source_url, sources):
            ok, score = verify_quote(quote, src.text)
            if ok:
                hit = (src, score)
                break
        if hit is None:
            dropped += 1
            continue
        seen.add(key)
        src, score = hit
        kept.append(
            VerifiedEvidence(
                url=src.url,
                channel=src.channel,
                quote_orig=quote,
                quote_en=(ev.quote_en or "").strip() or None,
                event_date=parse_day(ev.event_date, today=today),
                score=score,
                page_id=src.page_id,
            )  # fmt: skip
        )
    return kept, dropped


def finalize(
    out: QualifyOut,
    sources: Sequence[Source],
    *,
    today: date,
    recency_months: int,
    escalate_range: tuple[float, float] = ESCALATE_RANGE,
) -> Decision:
    conf = (
        out.confidence if isinstance(out.confidence, int | float) and math.isfinite(out.confidence) else 0.5
    )
    conf = min(1.0, max(0.0, float(conf)))
    evidence, dropped = verify_evidence(out, sources, today=today)
    verdict: Verdict = out.verdict
    notes: list[str] = []
    start = window_start(today, recency_months)

    dated = [e.event_date for e in evidence if e.event_date]
    claimed_last = parse_day(out.last_event_date, today=today)
    last = max([*dated, *([claimed_last] if claimed_last and evidence else [])], default=None)

    if verdict == "yes" and not evidence:
        verdict = "uncertain"
        notes.append("yes_without_verified_quote")
    if verdict == "yes" and dated and max(dated) < start:
        verdict = "uncertain"
        notes.append("evidence_outside_recency_window")

    tier = None
    if evidence:
        tier = "A" if any(d >= start for d in dated) else "B"
    low, high = escalate_range
    escalate = dropped > 0 or "yes_without_verified_quote" in notes
    escalate = escalate or (verdict in ("yes", "no", "uncertain") and low <= conf <= high)
    if dropped:
        notes.append(f"dropped_quotes={dropped}")
    return Decision(
        verdict=verdict,
        confidence=conf,
        audience=tuple(dict.fromkeys(a.strip().lower() for a in out.audience if a.strip()))[:8],
        event_types=tuple(dict.fromkeys(t.strip().lower() for t in out.event_types if t.strip()))[:10],
        last_event_date=last,
        rationale=(out.rationale or "").strip()[:500],
        evidence=tuple(evidence),
        dropped_quotes=dropped,
        evidence_tier=tier,
        needs_escalation=escalate,
        notes=tuple(notes),
    )


def no_signal_decision(reason: str = "no_prefilter_hits") -> Decision:
    return Decision(verdict="no_signal", confidence=None, rationale=reason, notes=(reason,))
