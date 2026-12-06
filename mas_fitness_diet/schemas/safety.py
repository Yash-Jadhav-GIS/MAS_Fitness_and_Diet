"""Rule-based safety assessment contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SafetyAssessment(BaseModel):
    risk_level: Literal["standard", "restricted", "stop"]
    flags: list[str] = Field(default_factory=list)
    restricted_areas: list[str] = Field(default_factory=list)
    professional_review_required: bool = False
    allow_nutrition_generation: bool = True
    allow_fitness_generation: bool = True
    reason: str | None = None
