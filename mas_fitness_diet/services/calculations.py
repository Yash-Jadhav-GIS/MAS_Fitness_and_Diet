"""Deterministic health-related calculations (HLD Part II, section 23).

These functions are deliberately plain Python: no LLM is asked to perform
arithmetic. Results are estimates with stated limitations; no calorie
deficit or surplus is applied automatically.
"""

from __future__ import annotations

from typing import Any

from config import constants
from schemas.metrics import CalculatedMetrics
from schemas.user_profile import UserProfile


def calculate_bmi(weight_kg: float, height_cm: float) -> float:
    """Return BMI = weight(kg) / height(m)^2, rounded to two decimals."""

    if weight_kg <= 0 or height_cm <= 0:
        raise ValueError("weight and height must be positive")
    height_m = height_cm / 100.0
    return round(weight_kg / (height_m * height_m), 2)


def classify_bmi(bmi: float) -> str:
    """Map BMI to a standard adult category."""

    for threshold, label in constants.BMI_CATEGORIES:
        if bmi < threshold:
            return label
    return "Obese range"


def calculate_bmr(
    weight_kg: float,
    height_cm: float,
    age: int,
    gender: Any,
) -> float:
    """Estimate BMR with the Mifflin-St Jeor equation.

    For ``other``/``prefer_not_to_say`` the average of the male and female
    constants is used; this is a neutral estimate, not a clinical value.
    """

    gender_value = getattr(gender, "value", gender)
    if gender_value == "male":
        constant = 5
    elif gender_value == "female":
        constant = -161
    elif gender_value in ("other", "prefer_not_to_say"):
        constant = -78
    else:
        raise ValueError(f"unsupported gender value: {gender_value!r}")

    bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + constant
    return round(bmr, 1)


def estimate_tdee(bmr: float, activity_level: Any) -> float:
    """Estimate total daily energy expenditure from BMR and activity."""

    level = getattr(activity_level, "value", activity_level)
    factor = constants.ACTIVITY_FACTORS.get(level, constants.ACTIVITY_FACTORS["moderate"])
    return round(bmr * factor, 1)


def calculate_weight_difference(
    current_kg: float, target_kg: float | None
) -> float | None:
    """Return target minus current weight (negative means weight loss)."""

    if target_kg is None:
        return None
    return round(target_kg - current_kg, 2)


def calculate_metrics(profile: UserProfile) -> CalculatedMetrics:
    """Build the metrics object consumed by the agents and the report."""

    bmi = calculate_bmi(profile.weight_kg, profile.height_cm)
    bmr = calculate_bmr(
        profile.weight_kg, profile.height_cm, profile.age, profile.gender
    )
    tdee = estimate_tdee(bmr, profile.activity_level)

    notes = [
        "BMI does not distinguish muscle mass from fat mass.",
        "BMR and TDEE are estimates from population formulas, not clinical measurements.",
        "No calorie deficit or surplus has been applied automatically.",
    ]
    if all(
        getattr(profile, field) == ""
        or getattr(profile, field) == []
        or getattr(profile, field) is None
        for field in (
            "medical_conditions",
            "allergies",
            "medications",
            "physical_limitations",
            "dietary_restrictions",
        )
    ):
        notes.append("No health constraints were reported by the user.")

    return CalculatedMetrics(
        bmi=bmi,
        bmi_category=classify_bmi(bmi),
        bmr_kcal=bmr,
        tdee_kcal=tdee,
        activity_factor=constants.ACTIVITY_FACTORS.get(
            getattr(profile.activity_level, "value", profile.activity_level),
            constants.ACTIVITY_FACTORS["moderate"],
        ),
        weight_difference_kg=calculate_weight_difference(
            profile.weight_kg, profile.target_weight_kg
        ),
        goal_label=getattr(profile.fitness_goal, "value", profile.fitness_goal),
        notes=notes,
        disclaimer=constants.GENERAL_NOTE,
    )
