"""AI goal-selection tests: controller pre-step plus LLM contract."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from application.controller import generate_user_report
from conftest import (
    AGENT_KEYS,
    GOAL_AGENT_KEY,
    default_payload,
    goal_payload,
    make_llm,
    valid_profile_data,
)
from schemas.user_profile import UserProfile
from services.goal_service import GOAL_FIELDS, GoalSuggestion, choose_goal
from utils.exceptions import StructuredOutputError


def _profile() -> UserProfile:
    return UserProfile.model_validate(valid_profile_data())


def test_choose_goal_returns_validated_suggestion():
    service, calls = make_llm(lambda _, __: goal_payload("weight_gain"))
    profile = _profile()

    suggestion = choose_goal(service, profile)

    assert isinstance(suggestion, GoalSuggestion)
    assert suggestion.fitness_goal.value == "weight_gain"
    assert len(calls.calls) == 1
    assert calls.calls[0]["agent"] == GOAL_AGENT_KEY


def test_goal_prompt_only_contains_goal_relevant_fields():
    service, calls = make_llm(lambda _, __: goal_payload("maintenance"))
    profile = _profile()

    choose_goal(service, profile, generated_on=date(2026, 10, 15))

    prompt = calls.calls[0]["user"]
    for field in GOAL_FIELDS:
        assert field in prompt
    assert "ESTIMATES" in prompt
    assert "Test User" not in prompt
    assert "Pune" not in prompt


def test_invalid_goal_suggestion_is_rejected():
    service, calls = make_llm(
        lambda _, __: {"fitness_goal": "not_a_real_goal"}, max_content_retries=0
    )
    with pytest.raises(StructuredOutputError):
        choose_goal(service, _profile())
    assert len(calls.calls) == 1


def test_goal_mode_ai_selects_goal_before_workflow():
    service, calls = make_llm(
        lambda agent, _: goal_payload("weight_loss")
        if agent == GOAL_AGENT_KEY
        else default_payload(agent)
    )
    response = generate_user_report(
        valid_profile_data(goal_mode="ai"), llm_service=service
    )

    assert response.success is True
    assert response.summary and "Goal: weight_loss" in response.summary
    agents = {call["agent"] for call in calls.calls}
    assert GOAL_AGENT_KEY in agents
    assert agents - {GOAL_AGENT_KEY} == set(AGENT_KEYS)
    assert calls.calls[0]["agent"] == GOAL_AGENT_KEY


def test_underage_ai_goal_request_makes_no_llm_calls():
    service, calls = make_llm()
    response = generate_user_report(
        valid_profile_data(age=17, goal_mode="ai"), llm_service=service
    )

    assert response.success is False
    assert response.error_code == "AGE_ELIGIBILITY"
    assert calls.calls == []


def test_goal_service_rejects_a_suggestion_without_a_goal():
    with pytest.raises(ValidationError):
        GoalSuggestion.model_validate({"rationale": "no goal"})
