"""Nutrition plan output contract: four meal tables of ten options each."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from config.constants import MEAL_KCAL_SPLIT, NUMBER_OF_MEAL_OPTIONS

MEAL_NAMES = ("breakfast", "lunch", "snacks", "dinner")


class NutrientEstimate(BaseModel):
    """Every value may be null when a responsible estimate cannot be made."""

    calories: float | None = Field(default=None, ge=0)
    protein_g: float | None = Field(default=None, ge=0)
    carbs_g: float | None = Field(default=None, ge=0)
    fat_g: float | None = Field(default=None, ge=0)
    note: str | None = None


class MealOption(BaseModel):
    option: str = Field(min_length=1)
    food_items: str = Field(min_length=1)
    total_kcal: float | None = Field(default=None, ge=0)
    note: str | None = None


class MealTable(BaseModel):
    meal: Literal["breakfast", "lunch", "snacks", "dinner"]
    kcal_share_pct: float = Field(ge=0, le=100)
    options: list[MealOption] = Field(
        min_length=NUMBER_OF_MEAL_OPTIONS, max_length=NUMBER_OF_MEAL_OPTIONS
    )


class NutritionPlan(BaseModel):
    strategy: str = Field(min_length=1)
    daily_targets: NutrientEstimate = Field(default_factory=NutrientEstimate)
    tables: list[MealTable] = Field(min_length=4, max_length=4)
    recommendations: list[str] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)

    @field_validator("tables")
    @classmethod
    def unique_meals(cls, value: list[MealTable]) -> list[MealTable]:
        names = [table.meal for table in value]
        if len(names) != len(set(names)) or set(names) != set(MEAL_NAMES):
            raise ValueError("nutrition plan needs exactly one table per meal")
        return value

    @model_validator(mode="after")
    def kcal_shares_sum_to_100(self) -> "NutritionPlan":
        total = round(sum(table.kcal_share_pct for table in self.tables), 2)
        if total != 100.0:
            raise ValueError("meal kcal shares must sum to 100")
        for table in self.tables:
            if table.kcal_share_pct != MEAL_KCAL_SPLIT[table.meal]:
                raise ValueError(f"{table.meal} kcal share must be {MEAL_KCAL_SPLIT[table.meal]}")
        return self
