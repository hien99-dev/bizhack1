"""LLM output schema for S7 (strict JSON schema via OpenRouter structured outputs).

Field order is generation order: the model collects evidence before it writes the verdict.
No numeric/length constraints in the schema (strict mode rejects several keywords); values are
clamped and validated in decide.py instead.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Verdict = Literal["yes", "no", "uncertain", "no_signal"]


class EvidenceOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_url: str = Field(description="URL of the SOURCE block the quote comes from")
    quote_orig: str = Field(description="Verbatim quote from that source, original language and script")
    quote_en: str = Field(description="English translation of the quote")
    event_date: str | None = Field(description="YYYY-MM-DD of the event the quote mentions, else null")


class QualifyOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    evidence: list[EvidenceOut] = Field(description="Up to 4 quotes that support the verdict")
    audience: list[str] = Field(description="Audience: children, teens, families, parents, schools ...")
    event_types: list[str] = Field(
        description="workshop, birthday_party, show, camp, kids_club, animation ..."
    )
    last_event_date: str | None = Field(description="YYYY-MM-DD of the latest dated event seen, else null")
    rationale: str = Field(description="One short English sentence explaining the verdict")
    verdict: Verdict
    confidence: float = Field(description="0.0-1.0")
