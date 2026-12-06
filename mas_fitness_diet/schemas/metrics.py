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
    notes: list[str] = Field(default_factory=list)
    disclaimer: str = ""
