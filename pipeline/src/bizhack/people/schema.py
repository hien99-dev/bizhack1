"""LLM output schema for S9 people extraction (route extract_people)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PersonOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    full_name: str = Field(description="Given name and surname exactly as written")
    role_raw: str = Field(description="Job title / role exactly as written next to the name, '' if none")
    email: str | None = Field(description="The person's own email if printed next to the name, else null")
    source_url: str = Field(description="URL of the SOURCE block")
    quote: str = Field(description="Short verbatim excerpt containing the name and the role")


class PeopleOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    people: list[PersonOut]
