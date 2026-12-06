"""End-to-end workflow / controller tests with mocked Groq responses."""

from __future__ import annotations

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
