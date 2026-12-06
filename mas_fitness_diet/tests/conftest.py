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
    meals = []
    for day in range(1, 8):
        breakfast = "Vegetable oats bowl" + (f" with {breakfast_extra}" if breakfast_extra else "")
        meals.append(
            {
                "day": day,
                "breakfast": {
                    "name": "Morning meal",
                    "description": breakfast + " and fruit",
                    "portions": "1 bowl",
                },
                "lunch": {
                    "name": "Lunch bowl",
                    "description": "Rice, lentils and steamed vegetables",
                    "portions": "1 plate",
                },
                "snack": {
                    "name": "Fruit snack",
                    "description": "Seasonal fruit with nuts",
                    "portions": "1 serving",
                },
                "dinner": {
                    "name": "Evening meal",
                    "description": "Vegetable curry with rice",
                    "portions": "1 plate",
                },
            }
        )
    return {
        "strategy": "Balanced vegetarian nutrition",
        "daily_targets": {
            "calories": 1900,
            "protein_g": 70,
            "carbs_g": 240,
            "fat_g": 55,
            "note": "Estimates only; needs vary between people.",
        },
        "meals": meals,
        "recommendations": ["Stay hydrated through the day."],
        "safety_notes": ["All nutrition values are approximate estimates."],
    }


def fitness_payload() -> dict:
    exercise = {
        "name": "Glute bridge",
        "sets": 2,
        "reps": 12,
        "rest_seconds": 60,
    }
    schedule = []
    for day in range(1, 8):
        rest = day in (2, 4, 7)
        schedule.append(
            {
                "day": day,
                "focus": "Recovery" if rest else "Full body",
                "is_rest_day": rest,
                "exercises": [] if rest else [dict(exercise)],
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


def default_payload(agent_key: str) -> dict:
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
