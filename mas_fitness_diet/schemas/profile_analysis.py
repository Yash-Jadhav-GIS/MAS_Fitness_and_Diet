"""Structured output of the profile analysis agent."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProfileAnalysis(BaseModel):
    goal_summary: str = Field(min_length=1)
    experience_level: str
    dietary_constraints: list[str] = Field(default_factory=list)
    physical_constraints: list[str] = Field(default_factory=list)
    safety_flags: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    recommendation_scope: Literal["general", "restricted", "stop"] = "general"
