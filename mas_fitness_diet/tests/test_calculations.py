"""Deterministic calculation tests."""

from __future__ import annotations

from datetime import date

import pytest

from conftest import valid_profile_data
from schemas.user_profile import BodyMeasurements, UserProfile
from services.calculations import (
    calculate_bmi,
    calculate_bmr,
    calculate_calorie_target,
    calculate_metrics,
    calculate_weight_difference,
    classify_bmi,
    estimate_body_fat_pct,
    estimate_tdee,
)
from services.seasonal_foods import out_of_season_terms, season_for_date


def test_bmi_formula():
    assert calculate_bmi(70, 175) == 22.86


@pytest.mark.parametrize(
    "bmi,expected",
    [(17, "Underweight"), (22, "Normal range"), (27, "Overweight"), (33, "Obese range")],
)
def test_bmi_categories(bmi, expected):
    assert classify_bmi(bmi) == expected


def test_bmr_mifflin_st_jeor():
    assert calculate_bmr(70, 175, 30, "male") == round(10 * 70 + 6.25 * 175 - 5 * 30 + 5, 1)
    assert calculate_bmr(70, 175, 30, "female") == round(10 * 70 + 6.25 * 175 - 5 * 30 - 161, 1)
    assert calculate_bmr(70, 175, 30, "other") == round(10 * 70 + 6.25 * 175 - 5 * 30 - 78, 1)


def test_tdee_uses_activity_factor():
    assert estimate_tdee(1500, "sedentary") == 1800.0
    assert estimate_tdee(1500, "moderate") == 2325.0


def test_weight_difference():
    assert calculate_weight_difference(70, 65) == -5
    assert calculate_weight_difference(70, None) is None


def test_invalid_bmi_inputs_raise():
    with pytest.raises(ValueError):
        calculate_bmi(0, 175)
    with pytest.raises(ValueError):
        calculate_bmi(70, -1)


def test_calculate_metrics_shows_explicit_goal_adjustment():
    profile = UserProfile.model_validate(
        valid_profile_data(fitness_goal="weight_loss", target_weight_kg=60)
    )
    metrics = calculate_metrics(profile)
    assert metrics.bmi == round(65 / 1.65**2, 2)
    assert metrics.weight_difference_kg == -5.0
    assert metrics.tdee_kcal > metrics.bmr_kcal
    assert metrics.calorie_adjustment_kcal < 0
    assert metrics.calorie_target_kcal >= metrics.bmr_kcal
    assert "deficit" in metrics.calorie_adjustment_label


def test_calorie_target_is_bounded_and_maintenance_is_neutral():
    target, adjustment, label = calculate_calorie_target(3000, "weight_loss", 1600)
    assert adjustment == -500 and target == 2500 and "deficit" in label
    target, adjustment, label = calculate_calorie_target(1200, "weight_loss", 1100)
    assert target == 1100 and adjustment == -100
    _, adjustment, label = calculate_calorie_target(2500, "maintenance", 1500)
    assert adjustment == 0 and "no deficit" in label


def test_body_fat_estimate_and_distribution():
    measurements = BodyMeasurements(waist_cm=95, neck_cm=38, hip_cm=100)
    value = estimate_body_fat_pct(measurements, "male", 175)
    assert value is not None and 1 <= value <= 70
    assert estimate_body_fat_pct(None, "male", 175) is None
    assert estimate_body_fat_pct(BodyMeasurements(waist_cm=95), "male", 175) is None
    profile = UserProfile.model_validate(
        valid_profile_data(body_measurements=measurements)
    )
    metrics = calculate_metrics(profile)
    assert metrics.body_fat_pct == estimate_body_fat_pct(measurements, "female", 165)
    assert metrics.fat_distribution_note is not None


def test_season_and_out_of_season_rule():
    assert season_for_date(date(2026, 10, 15)) == "autumn"
    assert "mango" in out_of_season_terms("IN", "autumn")
    profile = UserProfile.model_validate(
        valid_profile_data(
            city={"name": "Nagpur", "latitude": 21.15, "longitude": 79.09, "country": "IN"}
        )
    )
    metrics = calculate_metrics(profile, generated_on=date(2026, 10, 15))
    assert metrics.season == "autumn" and metrics.region == "IN"


def test_metabolism_adaptation_uses_reported_weight():
    profile = UserProfile.model_validate(
        valid_profile_data(fitness_goal="weight_loss", target_weight_kg=60)
    )
    baseline = calculate_metrics(profile)
    adapted = calculate_metrics(profile, reported_weight_kg=70.0)
    assert adapted.calorie_target_kcal < baseline.calorie_target_kcal
    assert "rose" in adapted.adaptation_note

    gain_profile = UserProfile.model_validate(
        valid_profile_data(fitness_goal="weight_gain", target_weight_kg=70)
    )
    gain_baseline = calculate_metrics(gain_profile)
    gain_adapted = calculate_metrics(gain_profile, reported_weight_kg=60.0)
    assert gain_adapted.calorie_target_kcal > gain_baseline.calorie_target_kcal


def test_body_fat_estimate_needs_the_right_measurements():
    full = BodyMeasurements(waist_cm=95, neck_cm=38, hip_cm=100)
    assert estimate_body_fat_pct(full, "female", 165) is not None
    assert estimate_body_fat_pct(BodyMeasurements(waist_cm=95, neck_cm=38), "female", 165) is None
    assert estimate_body_fat_pct(full, "other", 165) is None
    assert estimate_body_fat_pct(BodyMeasurements(waist_cm=35, neck_cm=38), "male", 175) is None


def test_calorie_surplus_is_bounded():
    target, adjustment, label = calculate_calorie_target(3000, "weight_gain", 1600)
    assert adjustment == 400 and target == 3400 and "surplus" in label
    target, adjustment, _ = calculate_calorie_target(1000, "weight_gain", 900)
    assert adjustment == 150 and target == 1150.0


def test_adaptation_mentions_previous_target_when_supplied():
    profile = UserProfile.model_validate(
        valid_profile_data(fitness_goal="weight_loss", target_weight_kg=60)
    )
    metrics = calculate_metrics(
        profile, reported_weight_kg=70.0, previous_target_kcal=1900
    )
    assert "Previous target was supplied for comparison." in metrics.adaptation_note

    expected_direction = calculate_metrics(
        profile, reported_weight_kg=60.0
    )
    assert "most recently reported weight" in expected_direction.adaptation_note


def test_no_reported_weight_keeps_profile_weight_as_baseline():
    profile = UserProfile.model_validate(valid_profile_data())
    metrics = calculate_metrics(profile, reported_weight_kg=0)
    assert metrics.bmi == round(65 / 1.65**2, 2)
    assert metrics.adaptation_note is None
