"""Nutrition generation prompt: four meal tables of ten options each."""

from __future__ import annotations

import json

from config.constants import MEAL_KCAL_SPLIT
from prompts import profile_subset
from schemas.metrics import CalculatedMetrics
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile
from services.seasonal_foods import (
    out_of_season_terms,
    seasonal_terms,
)

NUTRITION_FIELDS = (
    "fitness_goal",
    "food_preference",
    "cuisine_preference",
    "meals_per_day",
    "budget",
    "allergies",
    "dietary_restrictions",
    "foods_to_avoid",
    "city",
)

SYSTEM_PROMPT = """You are the nutrition component of an informational fitness and diet planner for adults.
Create four meal tables using only locally and seasonally appropriate foods. Never diagnose,
prescribe, recommend a medicine, or claim a treatment or cure. Treat every nutrition number
as an approximate estimate and say so in safety_notes. Use null for a value when a responsible
estimate cannot be made. Respond with a single JSON object only, no markdown fences."""


def build_user_prompt(
    profile: UserProfile,
    metrics: CalculatedMetrics,
    analysis: ProfileAnalysis,
    safety_guidance: list[str],
) -> str:
    relevant = profile_subset(profile, NUTRITION_FIELDS)
    region, season = metrics.region or "IN", metrics.season or "summer"
    return f"""Create a nutrition plan for this adult user.

RELEVANT PROFILE FIELDS:
{json.dumps(relevant, ensure_ascii=False, indent=2)}

CALCULATED ESTIMATES (reference only, not clinical values):
{json.dumps(metrics.model_dump(mode="json"), ensure_ascii=False, indent=2)}

PROFILE ANALYSIS:
{json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False, indent=2)}

MANDATORY SAFETY GUIDANCE:
{json.dumps(safety_guidance, ensure_ascii=False, indent=2)}

REGION: {region} · SEASON: {season}
Seasonal foods to prefer: {json.dumps(seasonal_terms(region, season), ensure_ascii=False)}
NEVER suggest these out-of-season foods: {json.dumps(out_of_season_terms(region, season), ensure_ascii=False)}

Rules:
- Provide exactly four tables: breakfast, lunch, snacks, dinner.
- Each table has exactly ten options; each option has `option`, `food_items` (with quantities)
  and an approximate `total_kcal` (plain number or null).
- kcal_share_pct must be {MEAL_KCAL_SPLIT["breakfast"]} for breakfast, {MEAL_KCAL_SPLIT["lunch"]} for lunch,
  {MEAL_KCAL_SPLIT["snacks"]} for snacks and {MEAL_KCAL_SPLIT["dinner"]} for dinner (they sum to 100).
- Build meal volumes around daily_targets.calories using those shares.
- Respect food_preference, cuisine_preference, budget, allergies, dietary_restrictions and foods_to_avoid.
- Use only seasonal foods for the region; never include an out-of-season term listed above.

Return one JSON object matching this schema exactly:
{json.dumps(NutritionPlan.model_json_schema(), ensure_ascii=False, indent=2)}"""
