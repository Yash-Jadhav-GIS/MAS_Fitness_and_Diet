"""Deterministic calculation tests."""

from __future__ import annotations

import pytest

from conftest import valid_profile_data
from schemas.user_profile import UserProfile
from services.calculations import (
    calculate_bmi,
    calculate_bmr,
    calculate_metrics,
    calculate_weight_difference,
    classify_bmi,
    estimate_tdee,
)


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


def test_calculate_metrics_has_no_automatic_deficit():
    profile = UserProfile.model_validate(
        valid_profile_data(fitness_goal="weight_loss", target_weight_kg=60)
    )
    metrics = calculate_metrics(profile)
    assert metrics.bmi == round(65 / 1.65**2, 2)
    assert metrics.weight_difference_kg == -5.0
    assert metrics.tdee_kcal > metrics.bmr_kcal
    assert any("No calorie deficit" in note for note in metrics.notes)
