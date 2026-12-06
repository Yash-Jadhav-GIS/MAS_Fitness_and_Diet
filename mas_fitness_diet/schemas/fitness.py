"""Workout plan output contract (HLD Part II, section 28)."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from config.constants import MAX_WORKOUT_DAYS


class Exercise(BaseModel):
    name: str = Field(min_length=1)
    sets: int = Field(ge=1, le=20)
    reps: int = Field(ge=1, le=100)
    rest_seconds: int = Field(ge=0, le=600)
    notes: str | None = None


class WorkoutDay(BaseModel):
    day: int = Field(ge=1, le=MAX_WORKOUT_DAYS)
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
        min_length=1, max_length=MAX_WORKOUT_DAYS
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
