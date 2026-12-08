"""Verify terminal logs show request progress without exposing profile data."""

from __future__ import annotations

import logging
from io import StringIO

from application.controller import generate_user_report
from conftest import (
    AGENT_KEYS,
    default_payload,
    make_llm,
    nutrition_payload,
    valid_profile_data,
)


def _capture_application_logs():
    logger = logging.getLogger("mas_fitness")
    previous_level = logger.level
    logger.setLevel(logging.INFO)
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    logger.addHandler(handler)
    return logger, handler, stream, previous_level


def _release_application_logs(logger, handler, previous_level):
    logger.removeHandler(handler)
    handler.close()
    logger.setLevel(previous_level)


def test_success_logs_request_and_workflow_steps_without_personal_data():
    logger, handler, stream, previous_level = _capture_application_logs()
    try:
        service, _ = make_llm()
        response = generate_user_report(
            valid_profile_data(full_name="PRIVATE_NAME", location="PRIVATE_CITY"),
            llm_service=service,
        )
    finally:
        _release_application_logs(logger, handler, previous_level)

    output = stream.getvalue()
    assert response.success
    assert f"REQUEST START request_id={response.request_id}" in output
    assert f"step=calculations" in output
    assert f"step=profile_analysis" in output
    assert f"step=nutrition_agent" in output
    assert f"step=fitness_agent" in output
    assert f"step=validation" in output
    assert f"step=pdf_generator" in output
    assert f"REQUEST COMPLETE request_id={response.request_id} status=success" in output
    assert "PRIVATE_NAME" not in output
    assert "PRIVATE_CITY" not in output


def test_failed_workflow_logs_failed_step_and_safe_error_type(monkeypatch):
    import graph.nodes as nodes

    def fail_with_private_value(state):
        raise RuntimeError("PRIVATE_PROFILE_VALUE")

    monkeypatch.setattr(nodes, "calculations_node", fail_with_private_value)
    logger, handler, stream, previous_level = _capture_application_logs()
    try:
        service, _ = make_llm()
        response = generate_user_report(
            valid_profile_data(location="PRIVATE_CITY"),
            llm_service=service,
        )
    finally:
        _release_application_logs(logger, handler, previous_level)

    output = stream.getvalue()
    assert response.success is False
    assert "STEP ERROR" in output
    assert "step=calculations exception=RuntimeError" in output
    assert f"REQUEST ERROR request_id={response.request_id} stage=workflow" in output
    assert "error_code=INTERNAL_ERROR" in output
    assert "PRIVATE_PROFILE_VALUE" not in output
    assert "PRIVATE_CITY" not in output


def test_invalid_input_logs_stage_and_error_code_without_submitted_values():
    logger, handler, stream, previous_level = _capture_application_logs()
    try:
        data = valid_profile_data(location="PRIVATE_CITY")
        data.pop("full_name")
        service, _ = make_llm()
        response = generate_user_report(data, llm_service=service)
    finally:
        _release_application_logs(logger, handler, previous_level)

    output = stream.getvalue()
    assert response.success is False
    assert f"stage=input_validation error_code=INVALID_INPUT" in output
    assert "PRIVATE_CITY" not in output


def test_exhausted_validation_logs_safe_failed_check_summary(monkeypatch):
    monkeypatch.setenv("MAX_CORRECTION_ATTEMPTS", "0")
    service, _ = make_llm(
        lambda agent, _: nutrition_payload(breakfast_extra="peanut")
        if agent == AGENT_KEYS[1]
        else default_payload(agent)
    )
    logger, handler, stream, previous_level = _capture_application_logs()
    try:
        response = generate_user_report(
            valid_profile_data(allergies=["peanut"]),
            llm_service=service,
        )
    finally:
        _release_application_logs(logger, handler, previous_level)

    output = stream.getvalue()
    assert response.success is False
    assert "VALIDATION RESULT" in output
    assert "deterministic_failed_checks=nutrition_restrictions" in output
    assert "reason=plan_validation_failed" in output
    assert "validation_error_count=" in output
    assert "peanut" not in output
