"""Schema and input validation tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from conftest import valid_profile_data
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.user_profile import UserProfile

from conftest import fitness_payload, nutrition_payload


def test_valid_adult_profile():
    profile = UserProfile.model_validate(valid_profile_data())
    assert profile.age == 30
    assert profile.fitness_goal.value == "maintenance"


@pytest.mark.parametrize("field,value", [("age", 0), ("workout_days", 8), ("meals_per_day", 2), ("height_cm", 0), ("weight_kg", -5)])
def test_invalid_numeric_values_rejected(field, value):
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(**{field: value}))


def test_age_exactly_18_is_allowed():
    assert UserProfile.model_validate(valid_profile_data(age=18)).age == 18


def test_underage_passes_schema_but_is_rejected_by_controller():
    # HLD section 22: eligibility is a controller rule, not a generic field error.
    assert UserProfile.model_validate(valid_profile_data(age=17)).age == 17


def test_contradictory_goal_and_target_rejected():
    with pytest.raises(ValidationError):
        UserProfile.model_validate(
            valid_profile_data(fitness_goal="weight_loss", target_weight_kg=70)
        )
    with pytest.raises(ValidationError):
        UserProfile.model_validate(
            valid_profile_data(fitness_goal="weight_gain", target_weight_kg=60)
        )


def test_invalid_enum_rejected():
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(gender="unknown"))


def test_target_must_be_positive_when_supplied():
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(target_weight_kg=-1))
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(target_weight_kg=0))


def test_small_positive_target_weight_is_allowed():
    # HLD §21.3 requires only positivity; the 20 kg floor applies to
    # current weight, not to a user's target.
    profile = UserProfile.model_validate(valid_profile_data(target_weight_kg=19.5))
    assert profile.target_weight_kg == 19.5


def test_text_lists_are_sanitized():
    profile = UserProfile.model_validate(
        valid_profile_data(allergies=["  peanut  ", "", "shellfish"], full_name="  A\u0000B  ")
    )
    assert profile.allergies == ["peanut", "shellfish"]
    assert "\x00" not in profile.full_name


def test_nutrition_schema_requires_seven_unique_days():
    plan = nutrition_payload()
    assert NutritionPlan.model_validate(plan).meals[6].day == 7
    plan["meals"] = plan["meals"][:6]
    with pytest.raises(ValidationError):
        NutritionPlan.model_validate(plan)


def test_fitness_schema_rejects_duplicate_days():
    data = fitness_payload()
    data["weekly_schedule"][1]["day"] = 1
    with pytest.raises(ValidationError):
        FitnessPlan.model_validate(data)


def test_nullable_nutrition_estimates_allowed():
    data = nutrition_payload()
    data["daily_targets"] = {"calories": None, "protein_g": None}
    assert NutritionPlan.model_validate(data).daily_targets.calories is None
