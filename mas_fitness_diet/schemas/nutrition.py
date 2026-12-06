"""Nutrition plan output contract (HLD Part II, section 27)."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from config.constants import NUMBER_OF_PLAN_DAYS


class NutrientEstimate(BaseModel):
    """Every value may be null when a responsible estimate cannot be made."""

    calories: float | None = Field(default=None, ge=0)
    protein_g: float | None = Field(default=None, ge=0)
    carbs_g: float | None = Field(default=None, ge=0)
    fat_g: float | None = Field(default=None, ge=0)
    note: str | None = None


class Meal(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    portions: str = Field(min_length=1)
    estimated_nutrition: NutrientEstimate | None = None


class DayMeals(BaseModel):
    day: int = Field(ge=1, le=NUMBER_OF_PLAN_DAYS)
    breakfast: Meal
    lunch: Meal
    snack: Meal | None = None
    dinner: Meal


class NutritionPlan(BaseModel):
    strategy: str = Field(min_length=1)
    daily_targets: NutrientEstimate = Field(default_factory=NutrientEstimate)
    meals: list[DayMeals] = Field(
        min_length=NUMBER_OF_PLAN_DAYS, max_length=NUMBER_OF_PLAN_DAYS
    )
    recommendations: list[str] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)

    @field_validator("meals")
    @classmethod
    def unique_days(cls, value: list[DayMeals]) -> list[DayMeals]:
        days = [meal.day for meal in value]
        if len(days) != len(set(days)) or sorted(days) != list(
            range(1, NUMBER_OF_PLAN_DAYS + 1)
        ):
            raise ValueError("meal plan must contain exactly one entry for days 1-7")
        return value
