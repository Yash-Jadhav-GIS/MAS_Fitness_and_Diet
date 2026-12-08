"""Streamlit UI smoke tests — the page must render without a configured key."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from conftest import fitness_payload, nutrition_payload, valid_profile_data
from schemas.profile_analysis import ProfileAnalysis
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from services.calculations import calculate_metrics
from services.report_builder import build_report_data

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _app() -> AppTest:
    return AppTest.from_file(str(APP_PATH), default_timeout=30).run()


def _by_label(widgets, label: str):
    return next(widget for widget in widgets if widget.label == label)


def test_app_renders_without_secrets():
    at = _app()

    assert not at.exception, at.exception
    assert at.title[0].value == "MAS Fitness & Diet Planner"
    assert len(at.form) == 1
    assert len(at.button) == 1

    # New inputs from the DOB/city/goal/activity changes are present.
    assert _by_label(at.date_input, "Date of birth*").value == date(
        date.today().year - 30, date.today().month, date.today().day
    )
    city = _by_label(at.selectbox, "City*")
    assert city.value == "Nagpur"
    assert len(city.options) == 20
    assert _by_label(at.radio, "Goal selection*").value == "manual"
    assert _by_label(at.multiselect, "Activity types*").value == ["gym"]
    workout_days = _by_label(at.slider, "Available workout days per week*")
    assert (workout_days.min, workout_days.max) == (3.0, 7.0)
    assert [expander.label for expander in at.expander] == ["Advanced options"]

    # Submitting the form must complete without an uncaught UI exception.
    # With no key configured, the app shows a friendly setup error.
    at.button[0].click().run()
    assert not at.exception, at.exception


def test_submit_sends_canonical_profile_and_check_in_weight(monkeypatch):
    import application.controller as controller

    calls: list[tuple[dict, dict]] = []

    def fake_generate(profile_data, **kwargs):
        calls.append((profile_data, kwargs))
        return controller.ReportResponse(
            success=True,
            message="Ready",
            pdf_bytes=b"%PDF-fake",
            summary="Goal: maintenance",
            request_id="rid",
        )

    monkeypatch.setattr(controller, "generate_user_report", fake_generate)
    at = _app()

    _by_label(at.date_input, "Date of birth*").set_value(date(1990, 1, 1))
    _by_label(at.selectbox, "City*").set_value("Mumbai")
    _by_label(at.selectbox, "Fitness goal*").set_value("maintenance")
    _by_label(at.multiselect, "Activity types*").set_value(["gym", "yoga"])
    _by_label(at.number_input, "Latest reported weight (kg, optional)").set_value(68.0)
    at.button[0].click().run()

    assert not at.exception, at.exception
    assert len(calls) == 1
    profile_data, kwargs = calls[0]

    assert profile_data["date_of_birth"] == "1990-01-01"
    assert profile_data["age"] == date.today().year - 1990
    assert profile_data["location"] == "Mumbai"
    assert profile_data["city"] == {
        "name": "Mumbai",
        "latitude": 19.076,
        "longitude": 72.8777,
        "country": "IN",
    }
    assert profile_data["goal_mode"] == "manual"
    assert profile_data["fitness_goal"] == "maintenance"
    assert profile_data["activity_types"] == ["gym", "yoga"]
    assert profile_data["body_measurements"] is None
    assert kwargs["reported_weight_kg"] == 68.0
    assert at.download_button, "a successful response must offer a PDF download"


def test_advanced_measurements_are_only_sent_when_entered(monkeypatch):
    import application.controller as controller

    calls: list[tuple[dict, dict]] = []

    def fake_generate(profile_data, **kwargs):
        calls.append((profile_data, kwargs))
        return controller.ReportResponse(success=False, message="No key")

    monkeypatch.setattr(controller, "generate_user_report", fake_generate)
    at = _app()

    _by_label(at.number_input, "Chest (cm)").set_value(90.0)
    _by_label(at.number_input, "Neck (cm)").set_value(38.0)
    at.button[0].click().run()

    assert not at.exception, at.exception
    assert len(calls) == 1
    measurements = calls[0][0]["body_measurements"]
    assert measurements["chest_cm"] == 90.0
    assert measurements["neck_cm"] == 38.0
    assert measurements["waist_cm"] is None
    assert at.error, "a failed response must show a friendly error"


def test_custom_pdf_controls_generate_download(monkeypatch):
    import application.controller as controller

    profile = UserProfile.model_validate(valid_profile_data())
    report_data = build_report_data(
        {
            "request_id": "ui-pdf-test",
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
    ).model_dump(mode="json")

    def fake_generate(profile_data, **kwargs):
        return controller.ReportResponse(
            success=True,
            message="Ready",
            pdf_bytes=b"%PDF-original",
            request_id="ui-pdf-test",
            report_data=report_data,
        )

    monkeypatch.setattr(controller, "generate_user_report", fake_generate)
    at = _app()
    at.button[0].click().run()

    assert not at.exception, at.exception
    generate_pdf = _by_label(at.button, "Generate PDF")
    generate_pdf.click().run()

    assert not at.exception, at.exception
    assert any(button.label == "⬇️ Download weekly plan" for button in at.download_button)

    _by_label(at.multiselect, "Meal slots").set_value(["Lunch"]).run()
    assert not at.exception, at.exception
    assert not at.download_button, "changing PDF options must invalidate the old download"
