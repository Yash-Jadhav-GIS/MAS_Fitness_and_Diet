"""Agent tests with mocked Groq responses."""

from __future__ import annotations

import json
from datetime import date

import pytest

from agents.fitness_agent import run_fitness_generation
from agents.nutrition_agent import run_nutrition_generation
from agents.profile_agent import run_profile_analysis
from agents.validation_agent import run_semantic_validation
from config.settings import Settings
from conftest import (
    AGENT_KEYS,
    default_payload,
    fitness_payload,
    make_llm,
    nutrition_payload,
    valid_profile_data,
)
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile
from services.calculations import calculate_metrics
from services.llm_service import LLMService, parse_json_response
from services.safety_service import assess_safety, build_safety_guidance
from utils.exceptions import ConfigurationError, StructuredOutputError


def _context(**overrides):
    profile = UserProfile.model_validate(valid_profile_data(**overrides))
    metrics = calculate_metrics(profile)
    analysis = ProfileAnalysis(
        goal_summary="Weight maintenance",
        experience_level="beginner",
    )
    safety = assess_safety(profile, analysis)
    return profile, metrics, analysis, safety


def test_profile_agent_accepts_fenced_json():
    fenced = "```json\n" + json.dumps(default_payload(AGENT_KEYS[0])) + "\n```"
    service, calls = make_llm(lambda key, _: fenced if key == AGENT_KEYS[0] else default_payload(key))
    profile, metrics, _, _ = _context()
    result = run_profile_analysis(service, profile, metrics)
    assert isinstance(result, ProfileAnalysis)
    assert result.goal_summary == "Weight maintenance"
    assert calls.calls[0]["agent"] == AGENT_KEYS[0]


@pytest.mark.parametrize("content", ["not json", "[]", ""])
def test_parse_json_rejects_invalid_content(content):
    with pytest.raises(StructuredOutputError):
        parse_json_response(content)


def test_invalid_json_raises_structured_output_error():
    service, _ = make_llm(lambda key, _: "not json" if key == AGENT_KEYS[0] else default_payload(key))
    profile, metrics, _, _ = _context()
    with pytest.raises(StructuredOutputError):
        run_profile_analysis(service, profile, metrics)


def test_schema_mismatch_raises_structured_output_error():
    service, _ = make_llm(lambda key, _: {"goal_summary": "Only one field"} if key == AGENT_KEYS[0] else default_payload(key))
    profile, metrics, _, _ = _context()
    with pytest.raises(StructuredOutputError):
        run_profile_analysis(service, profile, metrics)


def test_nutrition_and_fitness_agents_return_schema_objects():
    service, calls = make_llm()
    profile, metrics, analysis, safety = _context()
    guidance = build_safety_guidance(safety, profile)
    nutrition = run_nutrition_generation(service, profile, metrics, analysis, safety, guidance)
    fitness = run_fitness_generation(service, profile, metrics, analysis, safety, guidance)
    assert len(nutrition.tables) == 4
    assert all(len(table.options) == 10 for table in nutrition.tables)
    assert len(fitness.weekly_schedule) == 7
    assert {call["agent"] for call in calls.calls} == {AGENT_KEYS[1], AGENT_KEYS[2]}


def test_correction_feedback_is_injected():
    service, calls = make_llm()
    profile, metrics, analysis, safety = _context()
    result = run_nutrition_generation(
        service,
        profile,
        metrics,
        analysis,
        safety,
        build_safety_guidance(safety, profile),
        correction_feedback=["restricted_food_included: peanut"],
    )
    assert result.tables[0].meal == "breakfast"
    assert "CORRECTION REQUIRED" in calls.calls[0]["user"]
    assert "peanut" in calls.calls[0]["user"]


def test_semantic_validation_agent():
    service, _ = make_llm()
    profile, _, _, safety = _context()
    nutrition = NutritionPlan.model_validate(nutrition_payload())
    fitness = FitnessPlan.model_validate(fitness_payload())
    result = run_semantic_validation(service, profile, nutrition, fitness, safety)
    assert result.is_valid is True


def test_transient_api_error_is_retried():
    class RateLimitError(Exception):
        status_code = 429

    attempts = {"n": 0}

    def responder(key, _):
        if key == AGENT_KEYS[0] and attempts["n"] == 0:
            attempts["n"] += 1
            raise RateLimitError("rate limit")
        return default_payload(key)

    service, calls = make_llm(responder, max_transport_retries=2, retry_base_delay_seconds=0.0)
    profile, metrics, _, _ = _context()
    result = run_profile_analysis(service, profile, metrics)
    assert result.goal_summary == "Weight maintenance"
    assert len([call for call in calls.calls if call["agent"] == AGENT_KEYS[0]]) == 2


def test_missing_key_raises_configuration_error():
    service = LLMService(settings=Settings(groq_api_key=""))
    profile, metrics, _, _ = _context()
    with pytest.raises(ConfigurationError):
        run_profile_analysis(service, profile, metrics)


def test_schema_mismatch_is_retried_with_stricter_prompt():
    responses = [{"goal_summary": "Only one field"}, default_payload(AGENT_KEYS[0])]

    def responder(agent, _):
        return responses.pop(0) if agent == AGENT_KEYS[0] else default_payload(agent)

    service, calls = make_llm(responder, max_content_retries=2)
    profile, metrics, _, _ = _context()
    result = run_profile_analysis(service, profile, metrics)

    assert result.goal_summary == "Weight maintenance"
    profile_calls = [call for call in calls.calls if call["agent"] == AGENT_KEYS[0]]
    assert len(profile_calls) == 2
    assert "FAILED STRUCTURE VALIDATION" in profile_calls[1]["user"]


def test_numeric_field_with_units_is_retried():
    bad = nutrition_payload()
    bad["daily_targets"]["calories"] = "1900 kcal"
    responses = [bad, nutrition_payload()]

    def responder(agent, _):
        return responses.pop(0) if agent == AGENT_KEYS[1] else default_payload(agent)

    service, calls = make_llm(responder, max_content_retries=2)
    profile, metrics, analysis, safety = _context()
    plan = run_nutrition_generation(
        service,
        profile,
        metrics,
        analysis,
        safety,
        build_safety_guidance(safety, profile),
    )
    assert plan.daily_targets.calories == 1900
    nutrition_calls = [call for call in calls.calls if call["agent"] == AGENT_KEYS[1]]
    assert len(nutrition_calls) == 2
    assert "plain JSON numbers" in nutrition_calls[1]["user"]


def test_prompts_send_only_relevant_profile_fields():
    from prompts.fitness_prompt import build_user_prompt as build_fitness_prompt
    from prompts.nutrition_prompt import build_user_prompt as build_nutrition_prompt
    from prompts.profile_prompt import build_user_prompt as build_profile_prompt

    profile = UserProfile.model_validate(
        valid_profile_data(
            full_name="SECRET_NAME", location="SECRET_LOCATION", allergies=["peanut"]
        )
    )
    _, metrics, analysis, safety = _context()
    guidance = build_safety_guidance(safety, profile)

    nutrition_prompt = build_nutrition_prompt(profile, metrics, analysis, guidance)
    assert "SECRET_NAME" not in nutrition_prompt
    assert "SECRET_LOCATION" not in nutrition_prompt
    assert "peanut" in nutrition_prompt  # required for allergy avoidance

    fitness_prompt = build_fitness_prompt(profile, metrics, analysis, guidance)
    assert "SECRET_NAME" not in fitness_prompt
    assert "SECRET_LOCATION" not in fitness_prompt
    assert "peanut" not in fitness_prompt  # dietary data is not needed here

    profile_prompt = build_profile_prompt(profile, metrics)
    assert "SECRET_NAME" not in profile_prompt
    assert "SECRET_LOCATION" not in profile_prompt


def test_content_retries_are_bounded():
    service, calls = make_llm(
        lambda agent, _: {"goal_summary": "Only one field"}
        if agent == AGENT_KEYS[0]
        else default_payload(agent),
        max_content_retries=0,
    )
    profile, metrics, _, _ = _context()
    with pytest.raises(StructuredOutputError):
        run_profile_analysis(service, profile, metrics)


def test_nutrition_prompt_carries_season_and_table_rules():
    from prompts.nutrition_prompt import build_user_prompt

    profile = UserProfile.model_validate(
        valid_profile_data(
            city={"name": "Nagpur", "latitude": 21.15, "longitude": 79.09, "country": "IN"}
        )
    )
    metrics = calculate_metrics(profile, generated_on=date(2026, 10, 15))
    analysis = ProfileAnalysis(goal_summary="Maintenance", experience_level="beginner")

    prompt = build_user_prompt(profile, metrics, analysis, [])

    assert "REGION: IN" in prompt
    assert "SEASON: autumn" in prompt
    assert "mango" in prompt  # listed as out-of-season for autumn
    assert "exactly four tables" in prompt
    assert "exactly ten options" in prompt
    assert "kcal_share_pct" in prompt


def test_fitness_prompt_requires_unit_aware_and_varied_prescriptions():
    from prompts.fitness_prompt import build_user_prompt

    profile = UserProfile.model_validate(
        valid_profile_data(activity_types=["gym", "yoga"], workout_days=5)
    )
    metrics = calculate_metrics(profile)
    analysis = ProfileAnalysis(goal_summary="Maintenance", experience_level="beginner")

    prompt = build_user_prompt(profile, metrics, analysis, [])

    assert "Use exactly 5" in prompt
    assert "Activity types:" in prompt
    assert "gym" in prompt and "yoga" in prompt
    assert "cover the full body" in prompt
    assert 'unit="reps"' in prompt
    assert 'unit="seconds"' in prompt and '"duration"' in prompt
    assert "rep_range" in prompt and "duration_seconds" in prompt
