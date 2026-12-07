"""Primary input contract and its enumerations (HLD Part II, section 21)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from config.constants import (
    MAX_AGE,
    MAX_HEIGHT_CM,
    MAX_MEALS_PER_DAY,
    MAX_WEIGHT_KG,
    MIN_HEIGHT_CM,
    MIN_MEALS_PER_DAY,
    MIN_WEIGHT_KG,
    MIN_WORKOUT_DAYS,
    MAX_WORKOUT_DAYS,
)


class Gender(str, Enum):
    male = "male"
    female = "female"
    other = "other"
    prefer_not_to_say = "prefer_not_to_say"


class FitnessGoal(str, Enum):
    weight_loss = "weight_loss"
    weight_gain = "weight_gain"
    maintenance = "maintenance"


class ActivityLevel(str, Enum):
    sedentary = "sedentary"
    light = "light"
    moderate = "moderate"
    active = "active"


class WorkoutPreference(str, Enum):
    gym = "gym"
    home = "home"
    outdoor = "outdoor"


class ExperienceLevel(str, Enum):
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"


class WorkoutDuration(str, Enum):
    """HLD requires an enum; the concrete values are finalized here."""

    min_30 = "30_min"
    min_45 = "45_min"
    min_60 = "60_min"
    min_90 = "90_min"


class FoodPreference(str, Enum):
    vegetarian = "vegetarian"
    vegan = "vegan"
    eggetarian = "eggetarian"
    non_vegetarian = "non_vegetarian"


class CuisinePreference(str, Enum):
    indian = "indian"
    western = "western"
    mixed = "mixed"


class Budget(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


MAX_TEXT_LENGTH = 500


def sanitize_text(value: Any) -> str:
    """Strip control characters and cap length before the value reaches a prompt."""

    text = str(value)
    cleaned = "".join(ch for ch in text if ch.isprintable() or ch in "\t\n")
    return " ".join(cleaned.split())[:MAX_TEXT_LENGTH]


class UserProfile(BaseModel):
    """Validated user profile. ``age`` is enforced at the schema boundary too."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    # The age >= 18 rule is enforced as EligibilityError by the controller
    # (HLD section 22), so underage requests get their dedicated rejection
    # path before any LLM call instead of a generic field error.
    age: int = Field(ge=1, le=MAX_AGE)
    gender: Gender
    location: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    height_cm: float = Field(gt=0, ge=MIN_HEIGHT_CM, le=MAX_HEIGHT_CM)
    weight_kg: float = Field(gt=0, ge=MIN_WEIGHT_KG, le=MAX_WEIGHT_KG)

    medical_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    medications: str = ""
    physical_limitations: list[str] = Field(default_factory=list)
    dietary_restrictions: list[str] = Field(default_factory=list)

    fitness_goal: FitnessGoal
    # HLD §21.3: target weight only needs to be positive when supplied.
    target_weight_kg: float | None = Field(default=None, gt=0, le=MAX_WEIGHT_KG)
    activity_level: ActivityLevel
    workout_preference: WorkoutPreference
    experience_level: ExperienceLevel
    workout_days: int = Field(ge=MIN_WORKOUT_DAYS, le=MAX_WORKOUT_DAYS)
    workout_duration: WorkoutDuration

    food_preference: FoodPreference
    cuisine_preference: CuisinePreference
    meals_per_day: int = Field(ge=MIN_MEALS_PER_DAY, le=MAX_MEALS_PER_DAY)
    budget: Budget
    foods_to_avoid: list[str] = Field(default_factory=list)

    @field_validator("full_name", "location", "medications", mode="before")
    @classmethod
    def clean_text(cls, value: Any) -> str:
        return sanitize_text(value or "")

    @field_validator(
        "medical_conditions",
        "allergies",
        "physical_limitations",
        "dietary_restrictions",
        "foods_to_avoid",
        mode="before",
    )
    @classmethod
    def clean_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        cleaned: list[str] = []
        for item in value:
            text = sanitize_text(item)
            if text:
                cleaned.append(text)
        return cleaned

    @model_validator(mode="after")
    def check_goal_target_consistency(self) -> "UserProfile":
        """Reject obviously contradictory goal/target combinations."""

        if self.target_weight_kg is not None:
            if (
                self.fitness_goal == FitnessGoal.weight_loss
                and self.target_weight_kg >= self.weight_kg
            ):
                raise ValueError(
                    "target weight must be lower than current weight for a weight loss goal"
                )
            if (
                self.fitness_goal == FitnessGoal.weight_gain
                and self.target_weight_kg <= self.weight_kg
            ):
                raise ValueError(
                    "target weight must be higher than current weight for a weight gain goal"
                )
        return self
