"""Profile analysis prompt (version controlled)."""

from __future__ import annotations

import json

from schemas.metrics import CalculatedMetrics
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile

SYSTEM_PROMPT = """You are the profile-analysis component of a fitness and diet planner for adults.
Summarize the user's profile and identify stated dietary and physical constraints.
Never diagnose a condition, infer a diagnosis from symptoms, prescribe treatment,
or make medical suitability claims. Report only information that is present; put
genuinely missing information in missing_information. Use recommendation_scope
'restricted' when constraints need care and 'stop' only when the information makes
general recommendations unsafe. Respond with a single JSON object only, with no
markdown fences and no commentary."""


def build_user_prompt(profile: UserProfile, metrics: CalculatedMetrics) -> str:
    return f"""Analyze this adult user profile.

PROFILE:
{json.dumps(profile.model_dump(mode="json"), ensure_ascii=False, indent=2)}

CALCULATED ESTIMATES (do not recompute or correct these):
{json.dumps(metrics.model_dump(mode="json"), ensure_ascii=False, indent=2)}

Return one JSON object matching this schema exactly:
{json.dumps(ProfileAnalysis.model_json_schema(), ensure_ascii=False, indent=2)}

Use concise plain-English strings. safety_flags should contain short tokens such as
'food_allergy', 'medical_condition', 'physical_limitation' or 'medication' when
applicable, and an empty list otherwise."""
