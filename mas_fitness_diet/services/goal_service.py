"""AI goal selection for users who choose ``goal_mode='ai'``."""

from __future__ import annotations

import json
from datetime import date

from pydantic import BaseModel

from prompts import profile_subset
from schemas.metrics import CalculatedMetrics
from schemas.user_profile import FitnessGoal, UserProfile
from services.calculations import calculate_bmi, calculate_bmr, estimate_tdee
from services.llm_service import LLMService

GOAL_FIELDS = (
    "age",
    "gender",
    "height_cm",
    "weight_kg",
    "activity_level",
    "workout_preference",
    "experience_level",
    "target_weight_kg",
)

SYSTEM_PROMPT = """You choose one general fitness goal for an informational planner for adults.
Use only the information supplied. Never diagnose, prescribe treatment, or claim a medical
outcome. Return a single JSON object with a `fitness_goal` of weight_loss, weight_gain or
maintenance and a short non-medical `rationale`. No markdown fences or commentary."""


class GoalSuggestion(BaseModel):
    fitness_goal: FitnessGoal
    rationale: str = ""


def choose_goal(
    llm: LLMService, profile: UserProfile, generated_on: date | None = None
) -> GoalSuggestion:
    """Ask the LLM to pick a goal; the caller still validates the profile."""

    bmr = calculate_bmr(
        profile.weight_kg, profile.height_cm, profile.age, profile.gender
    )
    metrics = CalculatedMetrics(
        bmi=calculate_bmi(profile.weight_kg, profile.height_cm),
        bmi_category="",
        bmr_kcal=bmr,
        tdee_kcal=estimate_tdee(bmr, profile.activity_level),
        activity_factor=1.0,
        goal_label="unselected",
    )
    prompt = (
        "Choose a fitness goal from the supplied profile and estimates.\n"
        "PROFILE:\n"
        + json.dumps(profile_subset(profile, GOAL_FIELDS), ensure_ascii=False, indent=2)
        + "\nESTIMATES:\n"
        + json.dumps(metrics.model_dump(mode="json"), ensure_ascii=False, indent=2)
        + "\nReturn JSON matching: "
        + json.dumps(GoalSuggestion.model_json_schema(), ensure_ascii=False)
    )
    return GoalSuggestion.model_validate(
        llm.generate_structured(SYSTEM_PROMPT, prompt, GoalSuggestion).model_dump()
    )
