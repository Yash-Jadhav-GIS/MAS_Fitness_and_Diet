"""Presentation-ready report data passed to the PDF generator."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from config.constants import DISCLAIMER
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan


class ReportData(BaseModel):
    request_id: str
    generated_at: str
    full_name: str
    fitness_goal: str
    profile_summary: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    profile: dict[str, Any] = Field(default_factory=dict)
    nutrition: NutritionPlan | None = None
    fitness: FitnessPlan | None = None
    safety_notes: list[str] = Field(default_factory=list)
    general_recommendations: list[str] = Field(default_factory=list)
    profile_details: dict[str, Any] = Field(default_factory=dict)
    is_partial: bool = False
    disclaimer: str = DISCLAIMER
