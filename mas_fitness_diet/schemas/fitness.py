"""Workout plan output contract with unit-aware, varied prescriptions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from config.constants import NUMBER_OF_PLAN_DAYS

PrescriptionUnit = Literal["reps", "seconds", "duration", "bodyweight"]


class Exercise(BaseModel):
    name: str = Field(min_length=1)
    sets: int | None = Field(default=None, ge=1, le=20)
    rep_range: str | None = None
    duration_seconds: int | None = Field(default=None, ge=0, le=3600)
    intensity: str | None = None
    weight_range: str | None = None
    unit: PrescriptionUnit = "reps"
    why: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def prescription_matches_unit(self) -> "Exercise":
        if self.unit == "reps" and not self.rep_range:
            raise ValueError("reps-based exercises need a rep_range")
        if self.unit in ("seconds", "duration") and self.duration_seconds is None:
            raise ValueError("timed exercises need duration_seconds")
        return self


class WorkoutDay(BaseModel):
    day: int = Field(ge=1, le=NUMBER_OF_PLAN_DAYS)
    focus: str = Field(min_length=1)
    is_rest_day: bool = False
    exercises: list[Exercise] = Field(default_factory=list)
    alternative_activities: list[str] = Field(default_factory=list)
    duration_minutes: int | None = Field(default=None, ge=0, le=480)

    @field_validator("exercises")
    @classmethod
    def plausible_exercises(cls, value: list[Exercise]) -> list[Exercise]:
        if len(value) > 20:
            raise ValueError("a session cannot contain more than 20 exercises")
        return value


class FitnessPlan(BaseModel):
    strategy: str = Field(min_length=1)
    weekly_schedule: list[WorkoutDay] = Field(
        min_length=1, max_length=NUMBER_OF_PLAN_DAYS
    )
    warmup: list[str] = Field(default_factory=list)
    cooldown: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)

    @field_validator("weekly_schedule")
    @classmethod
    def unique_days(cls, value: list[WorkoutDay]) -> list[WorkoutDay]:
        days = [entry.day for entry in value]
        if len(days) != len(set(days)):
            raise ValueError("weekly schedule contains duplicate day numbers")
        return sorted(value, key=lambda entry: entry.day)
