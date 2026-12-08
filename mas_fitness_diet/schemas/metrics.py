"""Deterministic, estimated fitness metrics."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CalculatedMetrics(BaseModel):
    bmi: float = Field(ge=0)
    bmi_category: str
    bmr_kcal: float = Field(ge=0)
    tdee_kcal: float = Field(ge=0)
    activity_factor: float = Field(gt=0)
    weight_difference_kg: float | None = None
    goal_label: str
    body_fat_pct: float | None = None
    fat_distribution_note: str | None = None
    calorie_target_kcal: float | None = None
    calorie_adjustment_kcal: float | None = None
    calorie_adjustment_label: str | None = None
    adaptation_note: str | None = None
    season: str | None = None
    region: str | None = None
    notes: list[str] = Field(default_factory=list)
    disclaimer: str = ""
