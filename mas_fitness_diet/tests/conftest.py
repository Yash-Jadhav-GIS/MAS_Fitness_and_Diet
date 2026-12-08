"""Shared pytest fixtures. All LLM calls are mocked — no key/network needed."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

# Allow `pytest mas_fitness_diet/tests` from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import Settings  # noqa: E402
from services.llm_service import LLMService  # noqa: E402

AGENT_KEYS = (
    "profile-analysis component",
    "nutrition component",
    "workout component",
    "semantic validation component",
)
# The goal-selection call happens in the controller, before the workflow runs.
GOAL_AGENT_KEY = "goal selection component"


def valid_profile_data(**overrides) -> dict:
    data = {
        "full_name": "Test User",
        "age": 30,
        "gender": "female",
        "location": "Pune",
        "height_cm": 165.0,
        "weight_kg": 65.0,
        "medical_conditions": [],
        "allergies": [],
        "medications": "",
        "physical_limitations": [],
        "dietary_restrictions": [],
        "fitness_goal": "maintenance",
        "target_weight_kg": None,
        "activity_level": "moderate",
        "workout_preference": "home",
        "experience_level": "beginner",
        "workout_days": 4,
        "workout_duration": "45_min",
        "food_preference": "vegetarian",
        "cuisine_preference": "indian",
        "meals_per_day": 4,
        "budget": "medium",
        "foods_to_avoid": [],
    }
    data.update(overrides)
    return data


def profile_payload() -> dict:
    return {
        "goal_summary": "Weight maintenance",
        "experience_level": "beginner",
        "dietary_constraints": [],
        "physical_constraints": [],
        "safety_flags": [],
        "missing_information": [],
        "recommendation_scope": "general",
    }


def nutrition_payload(breakfast_extra: str = "") -> dict:
    def options(base: str, count: int = 10) -> list[dict]:
        result = []
        for index in range(1, count + 1):
            name = f"{base} option {index}"
            if base == "Breakfast" and index == 1 and breakfast_extra:
                name += f" with {breakfast_extra}"
            result.append(
                {
                    "option": name,
                    "food_items": f"1 bowl of {base.lower()} with fruit and nuts, approx. {index} items",
                    "total_kcal": 450 if index <= 3 else 400,
                }
            )
        return result

    return {
        "strategy": "Balanced vegetarian nutrition built around the daily calorie target",
        "daily_targets": {
            "calories": 1900,
            "protein_g": 70,
            "carbs_g": 240,
            "fat_g": 55,
            "note": "Estimates only; needs vary between people.",
        },
        "tables": [
            {"meal": "breakfast", "kcal_share_pct": 25.0, "options": options("Breakfast")},
            {"meal": "lunch", "kcal_share_pct": 30.0, "options": options("Lunch")},
            {"meal": "snacks", "kcal_share_pct": 15.0, "options": options("Snacks")},
            {"meal": "dinner", "kcal_share_pct": 30.0, "options": options("Dinner")},
        ],
        "recommendations": ["Stay hydrated through the day."],
        "safety_notes": ["All nutrition values are approximate estimates."],
    }


def fitness_payload() -> dict:
    exercise = {
        "name": "Glute bridge",
        "sets": 2,
        "rep_range": "10-12",
        "unit": "reps",
        "weight_range": "bodyweight",
        "why": "Glute activation",
    }
    cardio = {
        "name": "Brisk walking",
        "sets": None,
        "duration_seconds": 600,
        "intensity": "moderate",
        "unit": "duration",
    }
    schedule = []
    for day in range(1, 8):
        rest = day in (2, 4, 7)
        schedule.append(
            {
                "day": day,
                "focus": "Recovery" if rest else "Full body: chest, back, legs and core",
                "is_rest_day": rest,
                "exercises": [] if rest else [dict(exercise), dict(cardio)],
                "alternative_activities": [] if rest else ["Gentle walk"],
                "duration_minutes": None if rest else 45,
            }
        )
    return {
        "strategy": "Beginner general fitness",
        "weekly_schedule": schedule,
        "warmup": ["Arm circles", "Gentle mobility"],
        "cooldown": ["Slow breathing", "Light stretching"],
        "recommendations": ["Progress gradually and listen to your body."],
        "safety_notes": ["Stop if you feel pain or dizziness."],
    }


def validation_payload() -> dict:
    return {
        "is_valid": True,
        "errors": [],
        "warnings": [],
        "retryable": False,
        "failed_checks": [],
    }


def goal_payload(goal: str = "maintenance") -> dict:
    return {"fitness_goal": goal, "rationale": "General goal from the supplied profile."}


def default_payload(agent_key: str) -> dict:
    if agent_key == GOAL_AGENT_KEY:
        return goal_payload()
    if agent_key == AGENT_KEYS[0]:
        return profile_payload()
    if agent_key == AGENT_KEYS[1]:
        return nutrition_payload()
    if agent_key == AGENT_KEYS[2]:
        return fitness_payload()
    return validation_payload()


class FakeCompletions:
    def __init__(self, responder):
        self.responder = responder
        self.calls: list[dict] = []

    def create(self, **kwargs):
        system = kwargs["messages"][0]["content"]
        user = kwargs["messages"][1]["content"]
        if "choose one general fitness goal" in system:
            agent_key = GOAL_AGENT_KEY
        else:
            agent_key = next((key for key in AGENT_KEYS if key in system), "unknown")
        self.calls.append({"agent": agent_key, "user": user, "kwargs": kwargs})
        payload = self.responder(agent_key, user)
        content = json.dumps(payload) if not isinstance(payload, str) else payload
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


def make_llm(responder=None, **settings_overrides) -> tuple[LLMService, FakeCompletions]:
    """Return a mocked LLMService plus the fake completions call log."""

    responder = responder or (lambda agent_key, _: default_payload(agent_key))
    completions = FakeCompletions(responder)
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    options = {
        "groq_api_key": "test-only-placeholder",
        "max_transport_retries": 0,
        "retry_base_delay_seconds": 0.0,
    }
    options.update(settings_overrides)
    settings = Settings(**options)
    return LLMService(settings=settings, client=client), completions


@pytest.fixture
def llm():
    service, calls = make_llm()
    return service, calls


@pytest.fixture
def adult_profile():
    return valid_profile_data()
