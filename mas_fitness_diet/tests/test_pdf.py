"""In-memory PDF generation tests."""

from __future__ import annotations

import re
from datetime import date

import pytest
from reportlab import rl_config
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm

from conftest import fitness_payload, nutrition_payload, valid_profile_data
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.report import ReportData
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from services.calculations import calculate_metrics
from services.pdf_generator import _clean_text, generate_pdf
from services.report_builder import build_report_data
from templates.report_styles import AVAILABLE_WIDTH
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


def _page_count(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", data))


def test_header_footer_carry_request_and_page_numbers(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    report = build_report_data(_state())

    data = generate_pdf(report).getvalue()
    total = _page_count(data)

    assert total >= 1
    assert b"MAS FITNESS & DIET PLANNER" in data
    assert b"Not medical advice" in data
    for page in range(1, total + 1):
        assert f"Page {page} of {total}".encode() in data


def test_no_empty_pages_and_consistent_page_numbering(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    minimal_state = _state()
    minimal_state["nutrition_plan"] = None
    minimal_state["fitness_plan"] = None

    reports = (
        build_report_data(_state()),
        build_report_data(minimal_state),
    )

    for report in reports:
        data = generate_pdf(report).getvalue()
        total = _page_count(data)
        assert total >= 1
        for page in range(1, total + 1):
            assert f"Page {page} of {total}".encode() in data

        # Every page carries story content plus the three header/footer blocks.
        content_streams = [
            stream
            for stream in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S)
            if b"BT" in stream and b"Tj" in stream
        ]
        assert len(content_streams) == total
        assert all(stream.count(b"BT") >= 4 for stream in content_streams)


def test_tables_stay_inside_the_printable_width(monkeypatch):
    import reportlab.platypus as platypus

    real_table = platypus.Table
    widths_seen: list[float] = []

    def spy_table(rows, colWidths=None, **kwargs):
        widths_seen.append(sum(colWidths))
        return real_table(rows, colWidths=colWidths, **kwargs)

    monkeypatch.setattr(platypus, "Table", spy_table)
    report = build_report_data(_state())

    generate_pdf(report)

    usable = A4[0] - 2 * (18 * mm)
    assert AVAILABLE_WIDTH <= usable
    assert widths_seen
    assert all(width <= usable + 0.01 for width in widths_seen)


def test_pdf_embeds_a_unicode_font_and_normalizes_dashes():
    assert _clean_text("a\u2011b\u2013c") == "a-b-c"

    report = build_report_data(_state(full_name="Zoë – Àñ"))
    data = generate_pdf(report).getvalue()

    assert data.startswith(b"%PDF")
    assert b"DejaVuSans" in data
    assert b"FontFile2" in data


def test_report_builder_shows_dob_city_and_measurements():
    state = _state(
        date_of_birth=date(1990, 1, 1),
        city={"name": "Nagpur", "latitude": 21.15, "longitude": 79.09, "country": "IN"},
        body_measurements={"chest_cm": 90, "waist_cm": 80, "neck_cm": 38},
        activity_types=["gym", "yoga"],
    )

    details = build_report_data(state).profile_details

    assert details["Date of birth"] == "1990-01-01"
    assert "Nagpur, IN" in details["Canonical city"]
    assert "chest: 90.0 cm" in details["Body measurements"]
    assert "neck: 38.0 cm" in details["Body measurements"]
    assert details["Activity types"] == "Gym, Yoga"
    assert details["Goal mode"] == "Manual"
    assert details["Session duration"] == "45 Min"
    assert details["Workout preference"] == "Home"
