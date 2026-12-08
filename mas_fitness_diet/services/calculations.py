"""Deterministic health-related calculations (HLD Part II, section 23).

These functions are deliberately plain Python: no LLM is asked to perform
arithmetic. Results are estimates with stated limitations. The only calorie
adjustment is the bounded, goal-based one described in the next-phase spec.
"""

from __future__ import annotations

from datetime import date
from math import log10
from typing import Any

from config import constants
from schemas.metrics import CalculatedMetrics
from schemas.user_profile import BodyMeasurements, UserProfile
from services.seasonal_foods import region_for_city, season_for_date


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
    """Estimate BMR with the gender-specific Mifflin-St Jeor equation.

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


def estimate_body_fat_pct(
    measurements: BodyMeasurements | None, gender: Any, height_cm: float
) -> float | None:
    """US Navy circumference estimate; ``None`` when inputs are insufficient."""

    if measurements is None:
        return None
    waist = measurements.waist_cm
    neck = measurements.neck_cm
    if waist is None or neck is None or waist <= neck or height_cm <= 0:
        return None

    gender_value = getattr(gender, "value", gender)
    if gender_value == "male":
        denominator = (
            1.0324
            - 0.19077 * log10(waist - neck)
            + 0.15456 * log10(height_cm)
        )
    elif gender_value == "female":
        if measurements.hip_cm is None:
            return None
        denominator = (
            1.29579
            - 0.35004 * log10(waist + measurements.hip_cm - neck)
            + 0.22100 * log10(height_cm)
        )
    else:
        return None

    if denominator <= 0:
        return None
    value = 495 / denominator - 450
    return round(value, 1) if 1 <= value <= 70 else None


def calculate_calorie_target(
    tdee: float, goal: str, bmr: float
) -> tuple[float, float, str]:
    """Return (target, adjustment, label) with a bounded, goal-based change."""

    goal_value = getattr(goal, "value", goal)
    if goal_value == "weight_loss":
        adjustment = -min(500.0, 0.20 * tdee)
        label = "estimated deficit for weight loss"
    elif goal_value == "weight_gain":
        adjustment = min(400.0, 0.15 * tdee)
        label = "estimated surplus for weight gain"
    else:
        adjustment = 0.0
        label = "maintenance estimate (no deficit or surplus applied)"

    target = max(bmr, tdee + adjustment)
    return round(target, 1), round(target - tdee, 1), label


def calculate_metrics(
    profile: UserProfile,
    generated_on: date | None = None,
    reported_weight_kg: float | None = None,
    previous_target_kcal: float | None = None,
) -> CalculatedMetrics:
    """Build the metrics object consumed by the agents and the report."""

    current_weight = (
        reported_weight_kg
        if reported_weight_kg is not None and reported_weight_kg > 0
        else profile.weight_kg
    )
    bmi = calculate_bmi(current_weight, profile.height_cm)
    bmr = calculate_bmr(current_weight, profile.height_cm, profile.age, profile.gender)
    tdee = estimate_tdee(bmr, profile.activity_level)
    goal = getattr(profile.fitness_goal, "value", profile.fitness_goal)
    target, adjustment, label = calculate_calorie_target(tdee, goal, bmr)

    adaptation_note: str | None = None
    if reported_weight_kg is not None and reported_weight_kg > 0:
        delta = round(reported_weight_kg - profile.weight_kg, 2)
        if goal == "weight_loss" and delta > 0:
            target = round(max(bmr, target - min(300.0, 0.15 * tdee)), 1)
            adjustment = round(target - tdee, 1)
            adaptation_note = (
                "Reported weight rose during a weight-loss goal; target re-estimated downward."
            )
        elif goal == "weight_gain" and delta < 0:
            target = round(target + min(300.0, 0.15 * tdee), 1)
            adjustment = round(target - tdee, 1)
            adaptation_note = (
                "Reported weight fell during a weight-gain goal; target re-estimated upward."
            )
        else:
            adaptation_note = "Target re-estimated from the most recently reported weight."
        if previous_target_kcal is not None:
            adaptation_note += " Previous target was supplied for comparison."

    measurements = profile.body_measurements
    body_fat = estimate_body_fat_pct(measurements, profile.gender, profile.height_cm)
    distribution: str | None = None
    waist = measurements.waist_cm or measurements.belly_cm if measurements else None
    if waist is not None and waist / profile.height_cm > 0.5:
        distribution = "higher waist-to-height ratio reported"

    notes = [
        "BMI does not distinguish muscle mass from fat mass.",
        "BMR and TDEE are estimates from population formulas, not clinical measurements.",
        f"The calorie target is {label}; it is an estimate, not a prescription.",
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
            current_weight, profile.target_weight_kg
        ),
        goal_label=goal,
        body_fat_pct=body_fat,
        fat_distribution_note=distribution,
        calorie_target_kcal=target,
        calorie_adjustment_kcal=adjustment,
        calorie_adjustment_label=label,
        adaptation_note=adaptation_note,
        season=season_for_date(generated_on),
        region=region_for_city(profile.city),
        notes=notes,
        disclaimer=constants.GENERAL_NOTE,
    )
