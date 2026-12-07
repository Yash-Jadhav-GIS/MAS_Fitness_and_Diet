"""Authoritative deterministic validation (HLD Part II, section 30).

Soft semantic findings from the validation agent are merged separately and
never override a hard-constraint error from this module.
"""

from __future__ import annotations

import re
from typing import Iterable

from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.safety import SafetyAssessment
from schemas.user_profile import FoodPreference, UserProfile
from schemas.validation import ValidationResult

UNSUPPORTED_CLAIMS = (
    "cure",
    "cures",
    "treats",
    "treatment plan",
    "prescribe",
    "prescription",
    "dosage",
    "medically approved",
    "doctor approved",
    "guaranteed result",
)

FOOD_GROUP_TERMS = {
    "meat": ("meat", "chicken", "beef", "pork", "lamb", "mutton", "turkey"),
    "fish": ("fish", "salmon", "tuna", "seafood", "prawn", "shrimp"),
    "egg": ("egg", "eggs", "omelette", "omelet"),
    "dairy": ("milk", "cheese", "paneer", "yogurt", "curd", "ghee", "butter"),
    "honey": ("honey",),
}

EQUIPMENT_BY_ENVIRONMENT = {
    "home": ("barbell", "bench press", "leg press", "treadmill", "cable machine"),
    "outdoor": ("barbell", "bench press", "leg press", "treadmill", "cable machine"),
}

LIMITATION_EXERCISES = {
    "knee": ("jumping", "jump", "burpee", "running", "high-impact", "deep squat"),
    "back": ("deadlift", "bent-over", "sit-up", "crunch", "rowing"),
    "shoulder": ("overhead press", "upright row", "pull-up", "dips"),
    "wrist": ("plank", "push-up", "pushup"),
    "ankle": ("jumping", "jump", "running", "high-impact"),
    "hip": ("deep squat", "lunge", "high-impact"),
}


def _contains(text: str, term: str) -> bool:
    """Case-insensitive whole-term match, including simple plurals.

    A conservative match is intentional for allergen/restriction terms: it is
    safer to flag a phrase for correction than to let a restricted food pass.
    """

    cleaned = term.strip()
    if not cleaned:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(cleaned)}(?:s|es)?(?![a-z0-9])(?!-free)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _nutrition_text(plan: NutritionPlan) -> str:
    parts = [plan.strategy, plan.daily_targets.note or ""]
    parts.extend(plan.recommendations)
    parts.extend(plan.safety_notes)
    for day in plan.meals:
        for meal in (day.breakfast, day.lunch, day.snack, day.dinner):
            if meal is None:
                continue
            parts.extend([meal.name, meal.description, meal.portions])
            if meal.estimated_nutrition and meal.estimated_nutrition.note:
                parts.append(meal.estimated_nutrition.note)
    return " \n ".join(parts)


def _fitness_text(plan: FitnessPlan) -> str:
    parts = [plan.strategy]
    parts.extend(plan.warmup + plan.cooldown + plan.recommendations + plan.safety_notes)
    for entry in plan.weekly_schedule:
        parts.append(entry.focus)
        parts.extend(entry.alternative_activities)
        for exercise in entry.exercises:
            parts.append(exercise.name)
            if exercise.notes:
                parts.append(exercise.notes)
    return " \n ".join(parts)


def _forbidden_food_terms(profile: UserProfile) -> list[str]:
    terms = list(profile.allergies) + list(profile.foods_to_avoid)
    preference = getattr(profile.food_preference, "value", profile.food_preference)
    if preference == "vegan":
        for group in ("meat", "fish", "egg", "dairy", "honey"):
            terms.extend(FOOD_GROUP_TERMS[group])
    elif preference in ("vegetarian", "eggetarian"):
        for group in ("meat", "fish"):
            terms.extend(FOOD_GROUP_TERMS[group])
        if preference == "vegetarian":
            terms.extend(FOOD_GROUP_TERMS["egg"])
    terms.extend(profile.dietary_restrictions)
    return list(dict.fromkeys(term for term in terms if term.strip()))


def _validate_nutrition(
    profile: UserProfile,
    plan: NutritionPlan | None,
    safety: SafetyAssessment,
    errors: list[str],
    warnings: list[str],
    failed: list[str],
) -> None:
    if plan is None:
        if safety.allow_nutrition_generation:
            errors.append("nutrition_plan_missing")
            failed.append("nutrition_structure")
        return

    if len(plan.meals) != 7:
        errors.append("meal_plan_not_seven_days")
        failed.append("nutrition_structure")

    text = _nutrition_text(plan)
    for term in _forbidden_food_terms(profile):
        if _contains(text, term):
            errors.append(f"restricted_food_included: {term}")
            failed.append("nutrition_restrictions")

    for claim in UNSUPPORTED_CLAIMS:
        if _contains(text, claim):
            errors.append(f"unsupported_claim: {claim}")
            failed.append("nutrition_claims")

    if plan.daily_targets.calories is not None and not (
        0 < plan.daily_targets.calories <= 6000
    ):
        errors.append("implausible_calorie_target")
        failed.append("nutrition_estimates")

    if not plan.safety_notes and safety.professional_review_required:
        errors.append("missing_professional_review_note")
        failed.append("nutrition_safety")

    if plan.daily_targets.calories is None:
        warnings.append("no_calorie_target_estimate")

    for day in plan.meals:
        for meal_name, meal in (
            ("breakfast", day.breakfast),
            ("lunch", day.lunch),
            ("dinner", day.dinner),
        ):
            if len(meal.description) < 3:
                errors.append(f"incomplete_meal_day_{day.day}_{meal_name}")
                failed.append("nutrition_completeness")


def _validate_fitness(
    profile: UserProfile,
    plan: FitnessPlan | None,
    safety: SafetyAssessment,
    errors: list[str],
    warnings: list[str],
    failed: list[str],
) -> None:
    if plan is None:
        if safety.allow_fitness_generation:
            errors.append("fitness_plan_missing")
            failed.append("fitness_structure")
        return

    entries = plan.weekly_schedule
    if len(entries) != 7 or sorted(entry.day for entry in entries) != list(range(1, 8)):
        errors.append("weekly_schedule_not_seven_days")
        failed.append("fitness_structure")

    from config.constants import WORKOUT_DURATION_MINUTES

    training_days = [entry for entry in entries if not entry.is_rest_day]
    if len(training_days) > profile.workout_days:
        errors.append("too_many_training_days")
        failed.append("fitness_availability")

    duration = getattr(profile.workout_duration, "value", profile.workout_duration)
    expected_minutes = WORKOUT_DURATION_MINUTES.get(duration)
    for entry in training_days:
        if (
            expected_minutes is not None
            and entry.duration_minutes is not None
            and abs(entry.duration_minutes - expected_minutes) > 15
        ):
            errors.append(f"session_duration_mismatch_day_{entry.day}")
            failed.append("fitness_duration")
        if not entry.exercises:
            errors.append(f"no_exercises_day_{entry.day}")
            failed.append("fitness_completeness")
        if entry.duration_minutes is not None and not (
            10 <= entry.duration_minutes <= 480
        ):
            errors.append(f"implausible_duration_day_{entry.day}")
            failed.append("fitness_estimates")
    for entry in entries:
        if entry.is_rest_day and entry.exercises:
            errors.append(f"exercises_on_rest_day_{entry.day}")
            failed.append("fitness_recovery")

    text = _fitness_text(plan)
    environment = getattr(profile.workout_preference, "value", profile.workout_preference)
    for term in EQUIPMENT_BY_ENVIRONMENT.get(environment, ()):
        if _contains(text, term):
            errors.append(f"unavailable_equipment: {term}")
            failed.append("fitness_environment")

    for limitation in profile.physical_limitations:
        lowered = limitation.lower()
        for keyword, exercises in LIMITATION_EXERCISES.items():
            if keyword in lowered:
                for exercise in exercises:
                    if _contains(text, exercise):
                        errors.append(f"incompatible_exercise: {exercise}")
                        failed.append("fitness_limitations")

    for claim in UNSUPPORTED_CLAIMS:
        if _contains(text, claim):
            errors.append(f"unsupported_claim: {claim}")
            failed.append("fitness_claims")

    if not plan.warmup or not plan.cooldown:
        errors.append("missing_warmup_or_cooldown")
        failed.append("fitness_recovery")

    if not plan.safety_notes and safety.professional_review_required:
        errors.append("missing_professional_review_note")
        failed.append("fitness_safety")


def _validate_consistency(
    profile: UserProfile,
    nutrition: NutritionPlan | None,
    fitness: FitnessPlan | None,
    errors: list[str],
    failed: list[str],
) -> None:
    if nutrition is None or fitness is None:
        return
    combined = f"{_nutrition_text(nutrition)} \n {_fitness_text(fitness)}"
    goal = getattr(profile.fitness_goal, "value", profile.fitness_goal)
    contradictory = {
        "weight_loss": ("rapid weight gain", "high-calorie surplus"),
        "weight_gain": ("aggressive fat loss", "severe calorie deficit"),
        "maintenance": ("severe calorie deficit", "aggressive bulking"),
    }.get(goal, ())
    for phrase in contradictory:
        if _contains(combined, phrase):
            errors.append(f"goal_contradiction: {phrase}")
            failed.append("cross_component_consistency")


def validate_outputs(
    profile: UserProfile,
    nutrition: NutritionPlan | None,
    fitness: FitnessPlan | None,
    safety: SafetyAssessment,
) -> ValidationResult:
    """Run all hard checks and return a structured validation result."""

    errors: list[str] = []
    warnings: list[str] = []
    failed: list[str] = []

    _validate_nutrition(profile, nutrition, safety, errors, warnings, failed)
    _validate_fitness(profile, fitness, safety, errors, warnings, failed)
    _validate_consistency(profile, nutrition, fitness, errors, failed)

    # Stable, de-duplicated findings make correction prompts deterministic.
    errors = list(dict.fromkeys(errors))
    warnings = list(dict.fromkeys(warnings))
    failed = list(dict.fromkeys(failed))

    return ValidationResult(
        is_valid=not errors,
        errors=errors,
        warnings=warnings,
        retryable=bool(errors),
        failed_checks=failed,
    )


def merge_semantic_findings(
    deterministic: ValidationResult, semantic: ValidationResult | None
) -> ValidationResult:
    """Combine semantic findings with authoritative deterministic findings."""

    if semantic is None:
        return deterministic

    errors = list(dict.fromkeys(deterministic.errors + semantic.errors))
    warnings = list(dict.fromkeys(deterministic.warnings + semantic.warnings))
    failed = list(dict.fromkeys(deterministic.failed_checks + semantic.failed_checks))
    retryable = deterministic.retryable or (bool(errors) and semantic.retryable)

    return ValidationResult(
        is_valid=not errors,
        errors=errors,
        warnings=warnings,
        retryable=retryable,
        failed_checks=failed,
    )


def split_feedback_by_agent(errors: Iterable[str]) -> tuple[list[str], list[str]]:
    """Route error strings to the nutrition and fitness correction prompts."""

    nutrition_errors = [
        error
        for error in errors
        if error.startswith(
            (
                "nutrition",
                "meal",
                "restricted_food",
                "unsupported_claim",
                "implausible_calorie",
                "incomplete_meal",
                "no_calorie",
            )
        )
        or "food" in error
    ]
    fitness_errors = [
        error
        for error in errors
        if error.startswith(
            (
                "fitness",
                "weekly",
                "too_many",
                "no_exercises",
                "implausible_duration",
                "session_duration_mismatch",
                "exercises_on_rest",
                "unavailable_equipment",
                "incompatible_exercise",
                "missing_warmup",
            )
        )
    ]
    return nutrition_errors, fitness_errors
