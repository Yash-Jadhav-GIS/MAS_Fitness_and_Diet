"""Nutrition generation prompt (version controlled)."""

from __future__ import annotations

import json

from prompts import profile_subset
from schemas.metrics import CalculatedMetrics
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile

# Only what the nutrition agent needs; no name, location or unrelated health data.
NUTRITION_FIELDS = (
    "fitness_goal",
    "food_preference",
    "cuisine_preference",
    "meals_per_day",
    "budget",
    "allergies",
    "dietary_restrictions",
    "foods_to_avoid",
)

SYSTEM_PROMPT = """You are the nutrition component of an informational fitness and diet planner for adults.
Create a general seven-day meal schedule that respects the user's food preference,
cuisine, allergies, dietary restrictions, budget and foods to avoid. Never diagnose,
prescribe, recommend a medicine, or claim a treatment or cure. Treat every nutrition
number as an approximate estimate and say so in safety_notes. Use null for a target
or nutrient value when a responsible estimate cannot be made. Do not invent medical
requirements. Respond with a single JSON object only, with no markdown fences and no
commentary."""


def build_user_prompt(
    profile: UserProfile,
    metrics: CalculatedMetrics,
    analysis: ProfileAnalysis,
    safety_guidance: list[str],
) -> str:
    relevant = profile_subset(profile, NUTRITION_FIELDS)
    return f"""Create a seven-day nutrition plan for this adult user.

RELEVANT PROFILE FIELDS:
{json.dumps(relevant, ensure_ascii=False, indent=2)}

CALCULATED ESTIMATES (reference only, not clinical values):
{json.dumps(metrics.model_dump(mode="json"), ensure_ascii=False, indent=2)}

PROFILE ANALYSIS:
{json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False, indent=2)}

MANDATORY SAFETY GUIDANCE:
{json.dumps(safety_guidance, ensure_ascii=False, indent=2)}

Rules:
- Provide exactly one entry per day numbered 1 through 7.
- Each day needs breakfast, lunch and dinner; snack may be null.
- Describe meals briefly with approximate portions suitable for the cuisine.
- Respect food_preference, cuisine_preference, budget, allergies, dietary_restrictions and foods_to_avoid.
- `daily_targets` must be a JSON object, e.g. {{"calories": 1900, "protein_g": 70, "carbs_g": 240, "fat_g": 55, "note": "Estimates only"}}. Numeric fields must be plain JSON numbers without units or text (never "1900 kcal"); use null when an estimate is not responsible.

Return one JSON object matching this schema exactly:
{json.dumps(NutritionPlan.model_json_schema(), ensure_ascii=False, indent=2)}"""
