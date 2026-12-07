"""Eligibility, safety rules and deterministic validation tests."""

from __future__ import annotations

import pytest

from conftest import fitness_payload, nutrition_payload, valid_profile_data
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile
from services.safety_service import assess_safety, validate_eligibility
from services.validation_service import merge_semantic_findings, validate_outputs
from utils.exceptions import EligibilityError


def test_eligibility_boundary():
    with pytest.raises(EligibilityError):
        validate_eligibility(UserProfile.model_validate(valid_profile_data(age=17)))
    validate_eligibility(UserProfile.model_validate(valid_profile_data(age=18)))


def test_standard_profile():
    assessment = assess_safety(UserProfile.model_validate(valid_profile_data()))
    assert assessment.risk_level == "standard"
    assert assessment.allow_nutrition_generation and assessment.allow_fitness_generation


def test_allergy_and_restriction_flags():
    assessment = assess_safety(
        UserProfile.model_validate(
            valid_profile_data(allergies=["peanut"], dietary_restrictions=["no dairy"])
        )
    )
    assert assessment.risk_level == "restricted"
    assert "food_allergy" in assessment.flags
    assert "allergenic foods" in assessment.restricted_areas


def test_medical_condition_requires_professional_review():
    assessment = assess_safety(
        UserProfile.model_validate(valid_profile_data(medical_conditions=["diabetes"]))
    )
    assert assessment.risk_level == "restricted"
    assert assessment.professional_review_required is True


@pytest.mark.parametrize("condition", ["Pregnancy", "recent surgery", "chest pain"])
def test_stop_conditions_block_generation(condition):
    assessment = assess_safety(
        UserProfile.model_validate(valid_profile_data(medical_conditions=[condition]))
    )
    assert assessment.risk_level == "stop"
    assert not assessment.allow_nutrition_generation
    assert not assessment.allow_fitness_generation


def test_complex_medication_stops():
    assessment = assess_safety(
        UserProfile.model_validate(valid_profile_data(medications="chemotherapy"))
    )
    assert assessment.risk_level == "stop"


def test_analysis_flags_can_escalate():
    analysis = ProfileAnalysis(
        goal_summary="Maintenance",
        experience_level="beginner",
        recommendation_scope="stop",
    )
    assessment = assess_safety(UserProfile.model_validate(valid_profile_data()), analysis)
    assert assessment.risk_level == "stop"


def _validated_plans():
    return (
        NutritionPlan.model_validate(nutrition_payload()),
        FitnessPlan.model_validate(fitness_payload()),
    )


def test_validation_accepts_well_formed_plans():
    profile = UserProfile.model_validate(valid_profile_data())
    nutrition, fitness = _validated_plans()
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid
    assert result.errors == []


def test_validation_blocks_allergen_and_unsupported_claim():
    profile = UserProfile.model_validate(valid_profile_data(allergies=["peanut"]))
    nutrition, fitness = _validated_plans()
    plan_data = nutrition.model_dump(mode="json")
    plan_data["meals"][0]["breakfast"]["description"] = "peanut butter oats"
    nutrition = NutritionPlan.model_validate(plan_data)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert not result.is_valid
    assert any("restricted_food_included" in error for error in result.errors)
    assert result.retryable


def test_validation_enforces_vegan_preference():
    profile = UserProfile.model_validate(valid_profile_data(food_preference="vegan"))
    nutrition, fitness = _validated_plans()
    plan_data = nutrition.model_dump(mode="json")
    plan_data["meals"][0]["breakfast"]["description"] = "Oats with milk and fruit"
    nutrition = NutritionPlan.model_validate(plan_data)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any("restricted_food_included: milk" in error for error in result.errors)


def test_validation_enforces_available_workout_days():
    profile = UserProfile.model_validate(valid_profile_data(workout_days=2))
    nutrition, fitness = _validated_plans()
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any("too_many_training_days" in error for error in result.errors)


def test_validation_flags_unsupported_claims():
    profile = UserProfile.model_validate(valid_profile_data())
    nutrition, fitness = _validated_plans()
    plan_data = fitness.model_dump(mode="json")
    plan_data["recommendations"] = ["This will cure your back pain."]
    fitness = FitnessPlan.model_validate(plan_data)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any("unsupported_claim" in error for error in result.errors)


def test_allergen_plural_is_detected():
    profile = UserProfile.model_validate(valid_profile_data(allergies=["peanut"]))
    nutrition, fitness = _validated_plans()
    data = nutrition.model_dump(mode="json")
    data["meals"][0]["breakfast"]["description"] = "Oats with peanuts"
    nutrition = NutritionPlan.model_validate(data)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any("restricted_food_included" in error for error in result.errors)


def test_session_duration_must_match_selected_duration():
    profile = UserProfile.model_validate(valid_profile_data(workout_duration="90_min"))
    nutrition, fitness = _validated_plans()
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any(error.startswith("session_duration_mismatch") for error in result.errors)


def test_home_workouts_reject_gym_only_equipment():
    profile = UserProfile.model_validate(valid_profile_data(workout_preference="home"))
    nutrition, fitness = _validated_plans()
    data = fitness.model_dump(mode="json")
    data["weekly_schedule"][0]["exercises"] = [
        {"name": "Barbell bench press", "sets": 3, "reps": 8, "rest_seconds": 90}
    ]
    fitness = FitnessPlan.model_validate(data)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any("unavailable_equipment" in error for error in result.errors)


def test_physical_limitation_blocks_incompatible_exercise():
    profile = UserProfile.model_validate(
        valid_profile_data(physical_limitations=["knee injury"])
    )
    nutrition, fitness = _validated_plans()
    data = fitness.model_dump(mode="json")
    for entry in data["weekly_schedule"]:
        if not entry["is_rest_day"]:
            entry["exercises"] = [
                {
                    "name": "Jumping jacks",
                    "sets": 2,
                    "reps": 10,
                    "rest_seconds": 60,
                }
            ]
    fitness = FitnessPlan.model_validate(data)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert any("incompatible_exercise" in error for error in result.errors)


def test_semantic_merge_keeps_deterministic_authority():
    from schemas.validation import ValidationResult

    deterministic = ValidationResult(is_valid=False, errors=["meal_plan_not_seven_days"], retryable=True)
    semantic = ValidationResult(is_valid=True, errors=[], retryable=False)
    merged = merge_semantic_findings(deterministic, semantic)
    assert not merged.is_valid and merged.errors == ["meal_plan_not_seven_days"]
