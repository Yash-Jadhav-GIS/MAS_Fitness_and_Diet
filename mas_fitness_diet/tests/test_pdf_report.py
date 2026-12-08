"""Tests for the configurable, dynamic weekly-plan PDF export."""

from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from conftest import fitness_payload, nutrition_payload, valid_profile_data
from schemas.profile_analysis import ProfileAnalysis
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from services.calculations import calculate_metrics
from services.report_builder import build_report_data
from plan_builder import build_plan
from pdf_report import build_plan_pdf

FIXTURE = Path(__file__).parent / "fixtures" / "pdf_sample_plan.json"


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _pages(data: bytes):
    return PdfReader(BytesIO(data)).pages


def _report():
    profile = UserProfile.model_validate(
        valid_profile_data(
            body_measurements={
                "waist_cm": 80,
                "belly_cm": 85,
                "hip_cm": 100,
                "chest_cm": 90,
                "neck_cm": 35,
            },
            activity_types=["gym", "yoga"],
        )
    )
    state = {
        "request_id": "test-weekly",
        "generated_at": "2026-12-08 12:00",
        "user_profile": profile.model_dump(mode="json"),
        "calculated_metrics": calculate_metrics(profile).model_dump(mode="json"),
        "profile_analysis": ProfileAnalysis(
            goal_summary="General fitness", experience_level="beginner"
        ).model_dump(mode="json"),
        "safety_assessment": SafetyAssessment(
            risk_level="standard"
        ).model_dump(mode="json"),
        "nutrition_plan": nutrition_payload(),
        "fitness_plan": fitness_payload(),
    }
    return build_report_data(state)


@pytest.mark.parametrize(
    "options",
    [
        {"include_dashboard": True, "include_profile": False, "include_diet": False,
         "include_workout": False, "include_checkin": False},
        {"include_dashboard": False, "include_profile": False, "include_diet": False,
         "include_workout": True, "include_checkin": False, "workout_days": 3},
        {"include_dashboard": False, "include_profile": False, "include_diet": True,
         "include_workout": False, "include_checkin": False},
        {"include_dashboard": False, "include_profile": False, "include_diet": True,
         "include_workout": False, "include_checkin": False,
         "meal_slots": ["Breakfast", "Dinner"], "options_per_meal": 5},
        {"include_dashboard": True, "include_profile": True, "include_diet": True,
         "include_workout": True, "include_checkin": True, "workout_days": 3},
    ],
)
def test_pdf_sections_build_without_fixed_page_count(options):
    plan = _fixture()
    plan["options"].update(options)

    data = build_plan_pdf(plan)

    assert data.startswith(b"%PDF")
    assert len(_pages(data)) >= 1


def test_dashboard_only_is_one_page_and_has_footer():
    plan = _fixture()
    plan["options"].update(
        include_profile=False,
        include_diet=False,
        include_workout=False,
        include_checkin=False,
    )

    pages = _pages(build_plan_pdf(plan))
    assert len(pages) == 1
    assert "Page 1 of 1" in (pages[0].extract_text() or "")


@pytest.mark.parametrize("workout_days", [3, 5])
def test_workout_card_count_matches_selected_days(workout_days):
    plan = _fixture()
    plan["options"].update(
        include_dashboard=False,
        include_profile=False,
        include_diet=False,
        include_checkin=False,
        workout_days=workout_days,
    )
    plan["workouts"] = (plan["workouts"] * 2)[:workout_days]

    text = "\n".join(page.extract_text() or "" for page in _pages(build_plan_pdf(plan)))
    assert len(re.findall(r"Day \d+ ·", text)) == workout_days


def test_excluded_slot_is_absent_and_remaining_split_is_redistributed():
    report = _report()
    plan = build_plan(report, {"meal_slots": ["Lunch", "Dinner"]})

    assert sum(plan["calories"]["meal_split"].values()) == pytest.approx(1.0)
    text = "\n".join(page.extract_text() or "" for page in _pages(build_plan_pdf(plan)))
    assert "Breakfast" not in text
    assert "Snacks" not in text
    assert "Lunch" in text
    assert "Dinner" in text


def test_pdf_footer_has_actual_total_and_no_near_empty_pages():
    pages = _pages(build_plan_pdf(_fixture()))
    total = len(pages)
    for number, page in enumerate(pages, start=1):
        text = page.extract_text() or ""
        assert f"Page {number} of {total}" in text
        assert len(text.splitlines()) >= 5


def test_macro_energy_is_within_three_percent_of_target():
    plan = build_plan(_report())
    calories = plan["calories"]
    macro_energy = (
        calories["protein_g"] * 4
        + calories["carbs_g"] * 4
        + calories["fat_g"] * 9
    )
    assert abs(macro_energy - calories["target"]) <= calories["target"] * 0.03


def test_macro_energy_remains_within_three_percent_after_slot_removal():
    plan = build_plan(_report(), {"meal_slots": ["Lunch", "Dinner"]})
    calories = plan["calories"]
    macro_energy = (
        calories["protein_g"] * 4
        + calories["carbs_g"] * 4
        + calories["fat_g"] * 9
    )
    assert abs(macro_energy - calories["target"]) <= calories["target"] * 0.03


def test_special_and_hindi_text_do_not_crash_pdf_build():
    plan = _fixture()
    plan["name"] = "A & B <Member> नमस्ते"
    plan["meals"]["Breakfast"][0]["items"] = "Oats & fruit <100 g> नमस्ते"

    data = build_plan_pdf(plan)

    assert data.startswith(b"%PDF")
    text = "\n".join(page.extract_text() or "" for page in _pages(data))
    assert "A & B <Member>" in text


def test_more_workout_cards_do_not_reduce_page_count():
    plan = _fixture()
    plan["options"].update(
        include_dashboard=False,
        include_profile=False,
        include_diet=True,
        include_workout=True,
        include_checkin=False,
    )
    minimum = dict(plan)
    minimum["options"] = {**plan["options"], "meal_slots": ["Lunch"], "workout_days": 3}
    expanded = dict(plan)
    expanded["options"] = {
        **plan["options"],
        "meal_slots": ["Lunch"],
        "workout_days": 5,
    }
    expanded["workouts"] = (plan["workouts"] * 2)[:5]

    assert len(_pages(build_plan_pdf(expanded))) >= len(_pages(build_plan_pdf(minimum)))


def test_more_meal_slots_do_not_reduce_page_count():
    plan = _fixture()
    plan["options"].update(
        include_dashboard=False,
        include_profile=False,
        include_diet=True,
        include_workout=False,
        include_checkin=False,
        options_per_meal=10,
    )
    minimum = dict(plan)
    minimum["options"] = {**plan["options"], "meal_slots": ["Lunch"]}
    expanded = dict(plan)
    expanded["options"] = {
        **plan["options"],
        "meal_slots": ["Breakfast", "Lunch", "Snacks", "Dinner"],
    }
    assert len(_pages(build_plan_pdf(expanded))) >= len(_pages(build_plan_pdf(minimum)))


def test_missing_options_use_pdf_defaults():
    plan = _fixture()
    plan.pop("options")

    data = build_plan_pdf(plan)

    assert data.startswith(b"%PDF")
    assert len(_pages(data)) >= 1


def test_build_plan_reuses_existing_report_models_and_seasonal_context():
    plan = build_plan(_report())

    assert plan["city"] == "Pune"
    assert plan["season"]
    assert len(plan["meals"]["Breakfast"]) == 10
    assert len(plan["weekly_schedule"]) == 7


def test_invalid_pdf_options_are_rejected():
    with pytest.raises(ValueError, match="options_per_meal"):
        build_plan(_report(), {"options_per_meal": 11})
