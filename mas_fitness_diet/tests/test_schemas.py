"""Schema and input validation tests."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from conftest import valid_profile_data
from schemas.fitness import Exercise, FitnessPlan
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


def test_nutrition_schema_requires_four_tables_of_ten_options():
    plan = nutrition_payload()
    validated = NutritionPlan.model_validate(plan)
    assert len(validated.tables) == 4
    assert len(validated.tables[0].options) == 10
    plan["tables"][0]["options"] = plan["tables"][0]["options"][:9]
    with pytest.raises(ValidationError):
        NutritionPlan.model_validate(plan)
    plan = nutrition_payload()
    plan["tables"][0]["kcal_share_pct"] = 20.0
    with pytest.raises(ValidationError):
        NutritionPlan.model_validate(plan)


def test_fitness_schema_rejects_duplicate_days():
    data = fitness_payload()
    data["weekly_schedule"][1]["day"] = 1
    with pytest.raises(ValidationError):
        FitnessPlan.model_validate(data)


def test_exercise_units_are_consistent():
    assert Exercise(name="Row", rep_range="6-8").unit == "reps"
    with pytest.raises(ValidationError):
        Exercise(name="Row", unit="reps")
    with pytest.raises(ValidationError):
        Exercise(name="Run", unit="duration", rep_range="10")


def test_nullable_nutrition_estimates_allowed():
    data = nutrition_payload()
    data["daily_targets"] = {"calories": None, "protein_g": None}
    assert NutritionPlan.model_validate(data).daily_targets.calories is None


def test_age_is_derived_from_dob():
    today = date.today()
    born = date(today.year - 30, 6, 1)
    profile = UserProfile.model_validate(
        valid_profile_data(date_of_birth=born, age=99)
    )
    assert profile.age == 30


def test_underage_dob_still_passes_schema_for_controller_rule():
    today = date.today()
    born = date(today.year - 17, 6, 1)
    assert UserProfile.model_validate(valid_profile_data(date_of_birth=born)).age == 17


def test_canonical_city_and_measurements():
    profile = UserProfile.model_validate(
        valid_profile_data(
            city={"name": "Nagpur", "latitude": 21.15, "longitude": 79.09, "country": "IN"},
            body_measurements={"chest_cm": 90, "waist_cm": 80, "belly_cm": 85, "thigh_cm": 55},
        )
    )
    assert profile.city.name == "Nagpur"
    assert profile.body_measurements.waist_cm == 80
    with pytest.raises(ValidationError):
        UserProfile.model_validate(
            valid_profile_data(city={"name": "Nagpur", "latitude": 999, "longitude": 0, "country": "IN"})
        )


def test_activity_types_deduplicated_and_validated():
    profile = UserProfile.model_validate(
        valid_profile_data(activity_types=["gym", "gym", "yoga"])
    )
    assert [item.value for item in profile.activity_types] == ["gym", "yoga"]
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(activity_types=["spaceflight"]))


def test_goal_mode_and_weekly_day_minimum():
    profile = UserProfile.model_validate(valid_profile_data(goal_mode="ai"))
    assert profile.goal_mode.value == "ai"
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(workout_days=2))


def test_dob_age_boundary_and_invalid_dob():
    from datetime import timedelta

    today = date.today()

    def years_ago(years: int) -> date:
        try:
            return today.replace(year=today.year - years)
        except ValueError:  # 29 February
            return date(today.year - years, 3, 1)

    assert (
        UserProfile.model_validate(
            valid_profile_data(date_of_birth=years_ago(18), age=1)
        ).age
        == 18
    )
    # Underage DOBs pass the schema and are rejected by the controller.
    underage = UserProfile.model_validate(
        valid_profile_data(date_of_birth=years_ago(17) + timedelta(days=1))
    )
    assert underage.age < 18
    with pytest.raises(ValidationError):
        UserProfile.model_validate(valid_profile_data(date_of_birth=date(2099, 1, 1)))


def test_manual_goal_required_but_ai_mode_allows_a_missing_goal():
    with pytest.raises(ValidationError):
        UserProfile.model_validate(
            valid_profile_data(goal_mode="manual", fitness_goal=None)
        )
    profile = UserProfile.model_validate(
        valid_profile_data(goal_mode="ai", fitness_goal=None)
    )
    assert profile.goal_mode.value == "ai"
    assert profile.fitness_goal is None


def test_nutrition_schema_requires_unique_tables_and_full_split():
    plan = nutrition_payload()
    plan["tables"][1]["meal"] = "breakfast"
    with pytest.raises(ValidationError):
        NutritionPlan.model_validate(plan)

    plan = nutrition_payload()
    plan["tables"][3]["kcal_share_pct"] = 20.0  # sums to 90
    with pytest.raises(ValidationError):
        NutritionPlan.model_validate(plan)


def test_activity_types_accept_a_single_string():
    profile = UserProfile.model_validate(valid_profile_data(activity_types="yoga"))
    assert [item.value for item in profile.activity_types] == ["yoga"]


def test_timed_and_bodyweight_exercise_prescriptions():
    timed = Exercise(name="Walk", unit="duration", duration_seconds=600, intensity="easy")
    assert timed.duration_seconds == 600
    with pytest.raises(ValidationError):
        Exercise(name="Walk", unit="seconds")
    bodyweight = Exercise(name="Push-up", unit="bodyweight", rep_range="10-15")
    assert bodyweight.unit == "bodyweight"


def test_hip_and_neck_measurements_are_accepted():
    profile = UserProfile.model_validate(
        valid_profile_data(body_measurements={"hip_cm": 100, "neck_cm": 38})
    )
    assert profile.body_measurements.hip_cm == 100
    assert profile.body_measurements.neck_cm == 38
