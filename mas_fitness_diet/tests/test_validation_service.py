"""Deterministic validation and correction-routing tests."""

from __future__ import annotations

from datetime import date

import pytest

from conftest import fitness_payload, nutrition_payload, valid_profile_data
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from schemas.validation import ValidationResult
from services.safety_service import assess_safety
from services.validation_service import (
    merge_semantic_findings,
    split_feedback_by_agent,
    validate_outputs,
)


def _profile(**overrides) -> UserProfile:
    return UserProfile.model_validate(valid_profile_data(**overrides))


def _plans():
    return (
        NutritionPlan.model_validate(nutrition_payload()),
        FitnessPlan.model_validate(fitness_payload()),
    )


def _validate(profile, nutrition, fitness, generated_on=None):
    return validate_outputs(
        profile, nutrition, fitness, assess_safety(profile), generated_on=generated_on
    )


@pytest.mark.parametrize(
    "error,nutrition_expected,fitness_expected",
    [
        ("meal_tables_not_four", True, False),
        ("meal_table_breakfast_not_ten_options", True, False),
        ("kcal_share_mismatch_lunch", True, False),
        ("out_of_season_food: mango", True, False),
        ("training_days_mismatch_selected_days", False, True),
        ("missing_exercise_prescription_day_1", False, True),
        ("goal_contradiction: rapid weight gain", False, False),
    ],
)
def test_new_findings_route_to_the_owning_branch(
    error, nutrition_expected, fitness_expected
):
    nutrition_errors, fitness_errors = split_feedback_by_agent([error])

    assert (error in nutrition_errors) is nutrition_expected
    assert (error in fitness_errors) is fitness_expected


def test_well_formed_four_table_plan_has_no_structural_errors():
    nutrition, fitness = _plans()
    result = _validate(_profile(), nutrition, fitness, date(2026, 6, 15))

    assert result.is_valid is True
    assert result.errors == []
    assert "nutrition_structure" not in result.failed_checks
    assert "nutrition_split" not in result.failed_checks
    assert "full_body_coverage_unclear" not in result.warnings


def test_missing_table_and_wrong_split_are_reported():
    nutrition, fitness = _plans()
    nutrition.tables.pop()
    nutrition.tables[0].kcal_share_pct = 20.0

    result = _validate(_profile(), nutrition, fitness)

    assert result.is_valid is False
    assert "meal_tables_not_four" in result.errors
    assert any(error.startswith("kcal_share_mismatch") for error in result.errors)
    assert "nutrition_structure" in result.failed_checks
    assert "nutrition_split" in result.failed_checks


def test_short_option_list_is_reported():
    nutrition, fitness = _plans()
    nutrition.tables[0].options.pop()

    result = _validate(_profile(), nutrition, fitness)

    assert "meal_table_breakfast_not_ten_options" in result.errors
    assert "nutrition_structure" in result.failed_checks


def test_out_of_season_check_uses_generation_date():
    nutrition, fitness = _plans()
    nutrition.tables[1].options[0].food_items = "mango slices with yoghurt"

    autumn = _validate(_profile(), nutrition, fitness, date(2026, 10, 15))
    summer = _validate(_profile(), nutrition, fitness, date(2026, 6, 15))

    assert "out_of_season_food: mango" in autumn.errors
    assert "nutrition_season" in autumn.failed_checks
    assert not any(error.startswith("out_of_season") for error in summer.errors)


def test_training_day_count_must_match_the_selected_days():
    nutrition, fitness = _plans()

    result = _validate(_profile(workout_days=3), nutrition, fitness)

    assert "training_days_mismatch_selected_days" in result.errors
    assert "fitness_availability" in result.failed_checks


def test_missing_exercise_prescription_is_reported():
    nutrition, fitness = _plans()
    # Pydantic does not revalidate assignment; validation_service inspects the
    # in-memory object exactly as the correction loop does.
    fitness.weekly_schedule[0].exercises[0].rep_range = None

    result = _validate(_profile(), nutrition, fitness)

    assert "missing_exercise_prescription_day_1" in result.errors
    assert "fitness_completeness" in result.failed_checks


def test_unclear_full_body_coverage_is_only_a_warning():
    nutrition, fitness = _plans()
    for entry in fitness.weekly_schedule:
        entry.focus = "Light movement"

    result = _validate(_profile(), nutrition, fitness)

    assert result.is_valid is True
    assert "full_body_coverage_unclear" in result.warnings


def test_merge_keeps_deterministic_authority():
    deterministic = ValidationResult(
        is_valid=False,
        errors=["restricted_food_included: peanut"],
        warnings=["low_confidence"],
        retryable=True,
        failed_checks=["nutrition_restrictions"],
    )
    semantic = ValidationResult(
        is_valid=True, errors=[], warnings=["low_confidence"], retryable=False
    )

    merged = merge_semantic_findings(deterministic, semantic)

    assert merged.is_valid is False
    assert merged.errors == ["restricted_food_included: peanut"]
    assert merged.warnings == ["low_confidence"]
    assert merged.retryable is True
    assert merged.failed_checks == ["nutrition_restrictions"]


def test_merge_without_semantic_result_is_a_noop():
    deterministic = ValidationResult(
        is_valid=True, errors=[], warnings=[], retryable=False
    )
    assert merge_semantic_findings(deterministic, None) is deterministic


def test_safety_missing_plans_are_reported_only_when_allowed():
    profile = _profile()
    standard = assess_safety(profile)
    restricted = SafetyAssessment(
        risk_level="restricted",
        allow_nutrition_generation=False,
        allow_fitness_generation=False,
    )

    standard_result = validate_outputs(profile, None, None, standard)
    restricted_result = validate_outputs(profile, None, None, restricted)

    assert "nutrition_plan_missing" in standard_result.errors
    assert "fitness_plan_missing" in standard_result.errors
    assert restricted_result.errors == []
