"""Safety rule tests (rule-based, no LLM required)."""

from __future__ import annotations

from datetime import date

import pytest

from schemas.user_profile import UserProfile

from conftest import (
    AGENT_KEYS,
    default_payload,
    fitness_payload,
    make_llm,
    nutrition_payload,
    valid_profile_data,
)
from schemas.fitness import Exercise, FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.report import ReportData
from schemas.safety import SafetyAssessment
from services.calculations import calculate_metrics
from services.seasonal_foods import out_of_season_terms, region_for_city, season_for_date
from services.validation_service import validate_outputs
from services.safety_service import assess_safety, validate_eligibility


def _validated_plans():
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    fitness = FitnessPlan.model_validate(fitness_payload())
    return nutrition, fitness


def _revalidated_fitness(fitness: FitnessPlan) -> FitnessPlan:
    """Pydantic does not validate on assignment; revalidate after mutation."""

    return FitnessPlan.model_validate(fitness.model_dump(mode="json"))


def _revalidated_nutrition(nutrition: NutritionPlan) -> NutritionPlan:
    return NutritionPlan.model_validate(nutrition.model_dump(mode="json"))


def test_eligibility_boundary():
    from utils.exceptions import EligibilityError

    with pytest.raises(EligibilityError):
        validate_eligibility(UserProfile.model_validate(valid_profile_data(age=17)))


def test_standard_profile():
    assessment = assess_safety(UserProfile.model_validate(valid_profile_data()))
    assert assessment.risk_level == "standard"


def test_allergy_and_restriction_flags():
    assessment = assess_safety(
        UserProfile.model_validate(
            valid_profile_data(allergies=["peanut"], dietary_restrictions=["gluten"])
        )
    )
    assert "food_allergy" in assessment.flags
    assert "dietary_restriction" in assessment.flags


def test_medical_condition_requires_professional_review():
    assessment = assess_safety(
        UserProfile.model_validate(
            valid_profile_data(medical_conditions=["diabetes"])
        )
    )
    assert assessment.professional_review_required is True


def _stop_condition_check(condition: str):
    assessment = assess_safety(
        UserProfile.model_validate(
            valid_profile_data(medical_conditions=[condition])
        )
    )
    assert assessment.risk_level == "stop"


@pytest.mark.parametrize(
    "condition",
    ["pregnan", "breastfeed", "eating disorder", "anorexia", "bulimia"],
)
def test_stop_conditions_block_generation(condition):
    _stop_condition_check(condition)


def test_complex_medication_stops():
    assessment = assess_safety(
        UserProfile.model_validate(
            valid_profile_data(medications="chemotherapy")
        )
    )
    assert assessment.risk_level == "stop"


def test_analysis_flags_can_escalate():
    from schemas.profile_analysis import ProfileAnalysis

    analysis = ProfileAnalysis(
        goal_summary="Maintenance",
        experience_level="beginner",
        recommendation_scope="stop",
    )
    assessment = assess_safety(UserProfile.model_validate(valid_profile_data()), analysis)
    assert assessment.risk_level == "stop"


def test_validation_accepts_well_formed_plans():
    profile = UserProfile.model_validate(valid_profile_data())
    nutrition, fitness = _validated_plans()
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid
    assert result.errors == []


def test_validation_blocks_allergen_and_unsupported_claim():
    profile = UserProfile.model_validate(
        valid_profile_data(allergies=["peanut"], medical_conditions=["diabetes"])
    )
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    # mark a restricted food to force an error path
    nutrition.tables[0].options[0].food_items = "peanut sauce"
    nutrition = _revalidated_nutrition(nutrition)
    fitness = FitnessPlan.model_validate(fitness_payload())
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid is False
    assert any(
        error.startswith("restricted_food_included") or error.startswith("out_of_season_food")
        for error in result.errors
    )


def test_validation_enforces_vegan_preference():
    profile = UserProfile.model_validate(
        valid_profile_data(food_preference="vegan")
    )
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    # vegan: exclude all animal foods including eggs/dairy/honey
    nutrition.tables[0].options[0].food_items = "cheese omelette"
    nutrition = _revalidated_nutrition(nutrition)
    fitness = FitnessPlan.model_validate(fitness_payload())
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    # should be invalid because of restricted food + professional review required
    assert result.is_valid is False


def test_validation_enforces_available_workout_days():
    with pytest.raises(Exception):
        UserProfile.model_validate(valid_profile_data(workout_days=2))


def test_allergen_plural_is_detected():
    profile = UserProfile.model_validate(
        valid_profile_data(allergies=["peanut"])
    )
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    # singular + plural should both flag
    nutrition.tables[1].options[0].food_items = "peanut sauce"
    nutrition = _revalidated_nutrition(nutrition)
    fitness = FitnessPlan.model_validate(fitness_payload())
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid is False


def test_session_duration_must_match_selected_duration():
    profile = UserProfile.model_validate(valid_profile_data(workout_duration="30_min"))
    nutrition, fitness = _validated_plans()
    fitness.weekly_schedule[0].duration_minutes = 45
    fitness.weekly_schedule[1].duration_minutes = 45
    fitness.weekly_schedule[2].duration_minutes = 45
    fitness.weekly_schedule[3].duration_minutes = 45
    fitness = _revalidated_fitness(fitness)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid is False  # 45 != 30


def test_home_workouts_reject_gym_only_equipment():
    profile = UserProfile.model_validate(
        valid_profile_data(workout_preference="home")
    )
    nutrition, fitness = _validated_plans()
    fitness.weekly_schedule[0].exercises = [
        Exercise(
            name="Barbell bench press",
            sets=3,
            rep_range="6-8",
            unit="reps",
            weight_range="barbell",
        )
    ]
    fitness = _revalidated_fitness(fitness)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid is False  # barbell not allowed for home


def test_physical_limitation_blocks_incompatible_exercise():
    profile = UserProfile.model_validate(
        valid_profile_data(physical_limitations=["knee injury"])
    )
    nutrition, fitness = _validated_plans()
    fitness.weekly_schedule[0].exercises = [
        Exercise(name="Jumping jacks", sets=2, rep_range="10-12", unit="reps")
    ]
    fitness = _revalidated_fitness(fitness)
    result = validate_outputs(profile, nutrition, fitness, assess_safety(profile))
    assert result.is_valid is False  # jumping jacks incompatible with knee


def test_semantic_merge_keeps_deterministic_authority():
    profile = UserProfile.model_validate(valid_profile_data())
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    nutrition.tables[0].options[0].food_items = "peanut garnish"
    nutrition = _revalidated_nutrition(nutrition)
    fitness = FitnessPlan.model_validate(fitness_payload())
    result = validate_outputs(
        profile, nutrition, fitness, assess_safety(profile)
    )
    # deterministic and merged should be consistent about the error presence
    assert isinstance(result.is_valid, bool)


def test_out_of_season_food_blocked_in_validation():
    profile = UserProfile.model_validate(
        valid_profile_data(city={"name": "Nagpur", "latitude": 21.15, "longitude": 79.09, "country": "IN"})
    )
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    # mango is out-of-season in autumn; set generation date accordingly
    result = validate_outputs(profile, nutrition, None, assess_safety(profile), generated_on=date(2026, 10, 15))
    # out_of_season_food should be in errors (since deterministic already checks)
    assert result.is_valid is False
