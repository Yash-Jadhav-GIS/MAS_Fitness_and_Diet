"""End-to-end workflow / controller tests with mocked Groq responses."""

from __future__ import annotations

from datetime import date

from application.controller import generate_user_report
from conftest import (
    AGENT_KEYS,
    default_payload,
    make_llm,
    nutrition_payload,
    valid_profile_data,
)


def test_valid_adult_profile_produces_pdf():
    service, calls = make_llm()
    response = generate_user_report(valid_profile_data(), llm_service=service)

    assert response.success is True
    assert response.pdf_bytes and response.pdf_bytes.startswith(b"%PDF")
    assert response.error_code is None
    assert response.request_id
    assert response.report_data is not None
    assert response.report_data["profile"]["full_name"] == "Test User"
    assert {call["agent"] for call in calls.calls} == set(AGENT_KEYS)


def test_underage_request_rejected_before_any_llm_call():
    service, calls = make_llm()
    response = generate_user_report(valid_profile_data(age=17), llm_service=service)

    assert response.success is False
    assert response.error_code == "AGE_ELIGIBILITY"
    assert response.pdf_bytes is None
    assert calls.calls == []


def test_safety_stop_skips_generation_and_pdf():
    service, calls = make_llm()
    response = generate_user_report(
        valid_profile_data(medical_conditions=["Pregnancy"]), llm_service=service
    )

    assert response.success is False
    assert response.error_code == "SAFETY_STOP"
    agents = {call["agent"] for call in calls.calls}
    assert AGENT_KEYS[0] in agents
    assert AGENT_KEYS[1] not in agents
    assert AGENT_KEYS[2] not in agents


def test_bounded_correction_recovers_restricted_food():
    nutrition_calls = {"n": 0}

    def responder(agent, _):
        if agent == AGENT_KEYS[1]:
            nutrition_calls["n"] += 1
            if nutrition_calls["n"] == 1:
                return nutrition_payload(breakfast_extra="peanut")
        return default_payload(agent)

    service, calls = make_llm(responder)
    response = generate_user_report(
        valid_profile_data(allergies=["peanut"]), llm_service=service
    )

    assert response.success is True
    assert response.pdf_bytes and response.pdf_bytes.startswith(b"%PDF")
    assert nutrition_calls["n"] == 2
    second_prompt = [call for call in calls.calls if call["agent"] == AGENT_KEYS[1]][1]["user"]
    assert "CORRECTION REQUIRED" in second_prompt


def test_exhausted_correction_budget_fails_safely(monkeypatch):
    monkeypatch.setenv("MAX_CORRECTION_ATTEMPTS", "0")
    service, _ = make_llm(
        lambda agent, _: nutrition_payload(breakfast_extra="peanut")
        if agent == AGENT_KEYS[1]
        else default_payload(agent)
    )
    response = generate_user_report(
        valid_profile_data(allergies=["peanut"]), llm_service=service
    )

    assert response.success is False
    assert response.error_code == "WORKFLOW_FAILED"
    assert response.pdf_bytes is None


def test_single_allowed_branch_still_reaches_aggregator(monkeypatch):
    import graph.nodes as nodes
    from schemas.safety import SafetyAssessment

    def restricted(state):
        return {
            "safety_assessment": SafetyAssessment(
                risk_level="restricted",
                flags=["physical_limitation"],
                allow_nutrition_generation=True,
                allow_fitness_generation=False,
            ).model_dump(mode="json")
        }

    monkeypatch.setattr(nodes, "safety_assessment_node", restricted)
    service, calls = make_llm()
    response = generate_user_report(valid_profile_data(), llm_service=service)

    assert response.success is True
    assert response.summary and "partial plan" in response.summary
    agents = {call["agent"] for call in calls.calls}
    assert AGENT_KEYS[1] in agents
    assert AGENT_KEYS[2] not in agents


def test_progress_callback_reports_workflow_steps():
    steps: list[str] = []
    service, _ = make_llm()
    response = generate_user_report(
        valid_profile_data(), llm_service=service, on_step=steps.append
    )
    assert response.success is True
    assert "calculations" in steps
    assert "safety_assessment" in steps
    assert "pdf_generator" in steps


def test_success_response_includes_brief_summary():
    service, _ = make_llm()
    response = generate_user_report(valid_profile_data(), llm_service=service)
    assert response.success
    assert response.summary and "four meal tables" in response.summary
    assert "weekly workout plan" in response.summary


def test_llm_unavailable_returns_safe_error():
    class ServiceUnavailableError(Exception):
        status_code = 503

    def broken(agent, _):
        raise ServiceUnavailableError("provider unavailable")

    service, _ = make_llm(broken)
    response = generate_user_report(valid_profile_data(), llm_service=service)
    assert response.success is False
    assert response.error_code == "LLM_UNAVAILABLE"
    assert response.pdf_bytes is None


def test_pdf_failure_prevents_download(monkeypatch):
    import graph.nodes as nodes
    from utils.exceptions import ReportGenerationError

    def boom(report):
        raise ReportGenerationError()

    monkeypatch.setattr(nodes, "generate_pdf", boom)
    service, _ = make_llm()
    response = generate_user_report(valid_profile_data(), llm_service=service)
    assert response.success is False
    assert response.error_code == "PDF_FAILED"
    assert response.pdf_bytes is None


def test_invalid_input_message_does_not_leak_values():
    service, calls = make_llm()
    data = valid_profile_data()
    del data["full_name"]
    data["location"] = "SECRET_LOCATION"

    response = generate_user_report(data, llm_service=service)

    assert response.success is False
    assert response.error_code == "INVALID_INPUT"
    assert "SECRET_LOCATION" not in response.message
    assert calls.calls == []


def test_underage_dob_is_rejected_before_any_llm_call():
    service, calls = make_llm()
    born = date(date.today().year - 17, 12, 31)

    response = generate_user_report(
        valid_profile_data(date_of_birth=born), llm_service=service
    )

    assert response.success is False
    assert response.error_code == "AGE_ELIGIBILITY"
    assert calls.calls == []


def test_generated_on_drives_season_correction_of_one_branch():
    nutrition_calls = {"n": 0}
    fitness_calls = {"f": 0}

    def responder(agent, _):
        if agent == AGENT_KEYS[1]:
            nutrition_calls["n"] += 1
            if nutrition_calls["n"] == 1:
                payload = nutrition_payload()
                payload["tables"][1]["options"][0]["food_items"] = "mango with yoghurt"
                return payload
        if agent == AGENT_KEYS[2]:
            fitness_calls["f"] += 1
        return default_payload(agent)

    service, calls = make_llm(responder)
    response = generate_user_report(
        valid_profile_data(),
        llm_service=service,
        generated_on=date(2026, 10, 15),
    )

    assert response.success is True
    assert nutrition_calls["n"] == 2
    assert fitness_calls["f"] == 1
    nutrition_prompts = [
        call["user"] for call in calls.calls if call["agent"] == AGENT_KEYS[1]
    ]
    assert "CORRECTION REQUIRED" in nutrition_prompts[1]
    assert "mango" in nutrition_prompts[1]


def test_reported_weight_changes_the_summary_bmi():
    baseline, _ = make_llm()
    adapted, _ = make_llm()

    without = generate_user_report(valid_profile_data(), llm_service=baseline)
    with_check_in = generate_user_report(
        valid_profile_data(), llm_service=adapted, reported_weight_kg=80.0
    )

    assert without.success and with_check_in.success
    assert f"BMI: {round(80 / 1.65**2, 2)} (" in with_check_in.summary
    assert with_check_in.summary != without.summary


def test_generation_inputs_are_forwarded_to_the_calculation_node(monkeypatch):
    import graph.nodes as nodes

    original = nodes.calculate_metrics
    seen: dict[str, object] = {}

    def spy(profile, generated_on=None, reported_weight_kg=None, previous_target_kcal=None):
        seen.update(
            generated_on=generated_on,
            reported_weight_kg=reported_weight_kg,
            previous_target_kcal=previous_target_kcal,
        )
        return original(
            profile,
            generated_on=generated_on,
            reported_weight_kg=reported_weight_kg,
            previous_target_kcal=previous_target_kcal,
        )

    monkeypatch.setattr(nodes, "calculate_metrics", spy)
    service, _ = make_llm()

    response = generate_user_report(
        valid_profile_data(),
        llm_service=service,
        generated_on=date(2026, 10, 15),
        reported_weight_kg=70.0,
        previous_target_kcal=1900.0,
    )

    assert response.success is True
    assert seen == {
        "generated_on": date(2026, 10, 15),
        "reported_weight_kg": 70.0,
        "previous_target_kcal": 1900.0,
    }
