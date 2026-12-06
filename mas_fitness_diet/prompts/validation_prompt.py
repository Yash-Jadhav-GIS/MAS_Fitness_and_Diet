"""Semantic validation prompt (version controlled)."""

from __future__ import annotations

import json

from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from schemas.validation import ValidationResult

SYSTEM_PROMPT = """You are the semantic validation component of an informational fitness and diet planner.
Review the generated plans for completeness, internal consistency, preference adherence,
safety-restriction adherence and unsupported medical or treatment claims. You do not
diagnose or prescribe. Deterministic Python checks remain authoritative for hard
constraints; report only what you can actually observe. Return a single JSON object
with no markdown fences and no commentary."""


def build_user_prompt(
    profile: UserProfile,
    nutrition: NutritionPlan | None,
    fitness: FitnessPlan | None,
    safety: SafetyAssessment,
) -> str:
    return f"""Review the following generated plans.

USER CONSTRAINTS (summary only):
{json.dumps({
    "fitness_goal": profile.fitness_goal.value,
    "food_preference": profile.food_preference.value,
    "allergies": profile.allergies,
    "dietary_restrictions": profile.dietary_restrictions,
    "foods_to_avoid": profile.foods_to_avoid,
    "physical_limitations": profile.physical_limitations,
    "workout_days": profile.workout_days,
    "workout_preference": profile.workout_preference.value,
}, ensure_ascii=False, indent=2)}

SAFETY ASSESSMENT:
{json.dumps(safety.model_dump(mode="json"), ensure_ascii=False, indent=2)}

NUTRITION PLAN:
{json.dumps(nutrition.model_dump(mode="json") if nutrition else None, ensure_ascii=False, indent=2)}

FITNESS PLAN:
{json.dumps(fitness.model_dump(mode="json") if fitness else None, ensure_ascii=False, indent=2)}

Return one JSON object matching this schema exactly:
{json.dumps(ValidationResult.model_json_schema(), ensure_ascii=False, indent=2)}

Set is_valid=false and retryable=true only for fixable content problems. Use
retryable=false for problems that need a human decision."""
