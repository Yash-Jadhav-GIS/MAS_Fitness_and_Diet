"""Primary input contract and its enumerations (HLD Part II, section 21)."""

from __future__ import annotations

from datetime import date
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


class ActivityType(str, Enum):
    gym = "gym"
    cycling = "cycling"
    sports = "sports"
    swimming = "swimming"
    martial_arts = "martial_arts"
    jogging = "jogging"
    yoga = "yoga"
    other = "other"


class GoalMode(str, Enum):
    manual = "manual"
    ai = "ai"


MAX_TEXT_LENGTH = 500


def age_from_dob(born: date, today: date | None = None) -> int:
    """Whole years between ``born`` and ``today`` (local generation date)."""

    today = today or date.today()
    return today.year - born.year - (
        (today.month, today.day) < (born.month, born.day)
    )


class City(BaseModel):
    """Canonical location. Free-text names are never used as the stored city."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    country: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)


class BodyMeasurements(BaseModel):
    """Optional circumferences (cm) used only for an approximate body-fat estimate."""

    model_config = ConfigDict(extra="ignore")

    chest_cm: float | None = Field(default=None, ge=0, le=300)
    waist_cm: float | None = Field(default=None, ge=0, le=300)
    belly_cm: float | None = Field(default=None, ge=0, le=300)
    thigh_cm: float | None = Field(default=None, ge=0, le=300)
    neck_cm: float | None = Field(default=None, ge=0, le=300)
    hip_cm: float | None = Field(default=None, ge=0, le=300)


def sanitize_text(value: Any) -> str:
    """Strip control characters and cap length before the value reaches a prompt."""

    text = str(value)
    cleaned = "".join(ch for ch in text if ch.isprintable() or ch in "\t\n")
    return " ".join(cleaned.split())[:MAX_TEXT_LENGTH]


class UserProfile(BaseModel):
    """Validated user profile. ``age`` is enforced at the schema boundary too."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    # DOB is the source of truth when supplied; ``age`` is derived from it at
    # validation time so all existing consumers keep a plain integer.
    # The age >= 18 rule is enforced as EligibilityError by the controller
    # (HLD section 22), so underage requests get their dedicated rejection
    # path before any LLM call instead of a generic field error.
    date_of_birth: date | None = None
    age: int = Field(ge=1, le=MAX_AGE)
    gender: Gender
    location: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    city: City | None = None
    height_cm: float = Field(gt=0, ge=MIN_HEIGHT_CM, le=MAX_HEIGHT_CM)
    weight_kg: float = Field(gt=0, ge=MIN_WEIGHT_KG, le=MAX_WEIGHT_KG)

    medical_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    medications: str = ""
    physical_limitations: list[str] = Field(default_factory=list)
    dietary_restrictions: list[str] = Field(default_factory=list)
    body_measurements: BodyMeasurements | None = None

    goal_mode: GoalMode = GoalMode.manual
    fitness_goal: FitnessGoal | None = None
    # HLD §21.3: target weight only needs to be positive when supplied.
    target_weight_kg: float | None = Field(default=None, gt=0, le=MAX_WEIGHT_KG)
    activity_level: ActivityLevel
    workout_preference: WorkoutPreference
    activity_types: list[ActivityType] = Field(default_factory=list)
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

    @field_validator("activity_types", mode="before")
    @classmethod
    def clean_activity_types(cls, value: Any) -> list[Any]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def derive_age_from_dob(self) -> "UserProfile":
        if self.date_of_birth is not None:
            computed = age_from_dob(self.date_of_birth)
            if not (1 <= computed <= MAX_AGE):
                raise ValueError("date_of_birth implies an unsupported age")
            self.age = computed
        return self

    @model_validator(mode="after")
    def goal_required_for_manual_mode(self) -> "UserProfile":
        if self.goal_mode == GoalMode.manual and self.fitness_goal is None:
            raise ValueError("fitness_goal is required for a manual goal")
        return self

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
