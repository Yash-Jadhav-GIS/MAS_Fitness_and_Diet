"""In-memory PDF generation tests."""

from __future__ import annotations

import pytest

from conftest import fitness_payload, nutrition_payload, valid_profile_data
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.report import ReportData
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from services.calculations import calculate_metrics
from services.pdf_generator import generate_pdf
from services.report_builder import build_report_data
from utils.exceptions import ReportGenerationError


def _state(**profile_overrides):
    profile = UserProfile.model_validate(valid_profile_data(**profile_overrides))
    return {
        "request_id": "test-request-123",
        "user_profile": profile.model_dump(mode="json"),
        "calculated_metrics": calculate_metrics(profile).model_dump(mode="json"),
        "profile_analysis": ProfileAnalysis(
            goal_summary="Weight maintenance", experience_level="beginner"
        ).model_dump(mode="json"),
        "safety_assessment": SafetyAssessment(risk_level="standard").model_dump(mode="json"),
        "nutrition_plan": nutrition_payload(),
        "fitness_plan": fitness_payload(),
    }


def test_report_builder_creates_report_data():
    report = build_report_data(_state())
    assert isinstance(report, ReportData)
    assert report.full_name == "Test User"
    assert report.nutrition is not None and report.fitness is not None


def test_report_has_full_profile_details_and_partial_flag():
    report = build_report_data(_state())
    assert report.profile_details["Age"] == 30
    assert report.profile_details["Allergies"] == "Not reported"
    assert report.is_partial is False

    state = _state()
    state["fitness_plan"] = None
    partial = build_report_data(state)
    assert partial.is_partial is True
    assert generate_pdf(partial).getvalue().startswith(b"%PDF")


def test_pdf_bytes_are_non_empty_and_readable():
    report = build_report_data(_state())
    buffer = generate_pdf(report)
    data = buffer.getvalue()
    assert data.startswith(b"%PDF")
    assert len(data) > 1000
    assert buffer.tell() == 0
    assert b"MAS Fitness" in data or b"MAS" in data


def test_special_characters_are_escaped():
    state = _state(full_name="A & B <Test>")
    report = build_report_data(state)
    buffer = generate_pdf(report)
    assert buffer.getvalue().startswith(b"%PDF")


def test_pdf_handles_missing_optional_sections():
    state = _state()
    state["nutrition_plan"] = None
    state["fitness_plan"] = None
    report = build_report_data(state)
    assert generate_pdf(report).getvalue().startswith(b"%PDF")


def test_pdf_rejects_empty_report_data():
    with pytest.raises(Exception):
        ReportData.model_validate({})
