"""Workout generation prompt (version controlled)."""

from __future__ import annotations

import json

from config.constants import WORKOUT_DURATION_MINUTES
from schemas.fitness import FitnessPlan
from schemas.metrics import CalculatedMetrics
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile

SYSTEM_PROMPT = """You are the workout component of an informational fitness planner for adults.
Create a general weekly training schedule matched to the user's goal, experience,
environment, available days and session length. Never diagnose, prescribe treatment,
or claim medical approval. Respect reported physical limitations and include warm-up,
cool-down and recovery guidance. Do not invent exercises that require equipment the
user does not have. Respond with a single JSON object only, with no markdown fences
and no commentary."""


def build_user_prompt(
    profile: UserProfile,
    metrics: CalculatedMetrics,
    analysis: ProfileAnalysis,
    safety_guidance: list[str],
) -> str:
    duration = WORKOUT_DURATION_MINUTES.get(
        getattr(profile.workout_duration, "value", profile.workout_duration), 45
    )
    return f"""Create a weekly workout plan for this adult user.

PROFILE:
{json.dumps(profile.model_dump(mode="json"), ensure_ascii=False, indent=2)}

CALCULATED ESTIMATES (reference only, not clinical values):
{json.dumps(metrics.model_dump(mode="json"), ensure_ascii=False, indent=2)}

PROFILE ANALYSIS:
{json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False, indent=2)}

MANDATORY SAFETY GUIDANCE:
{json.dumps(safety_guidance, ensure_ascii=False, indent=2)}

Rules:
- The user trains {profile.workout_days} day(s) per week for about {duration} minutes per session.
- Include at most {profile.workout_days} training days; the remaining days must be rest days.
- Training environment: {getattr(profile.workout_preference, 'value', profile.workout_preference)}.
- Experience level: {getattr(profile.experience_level, 'value', profile.experience_level)}.
- Number weekly entries 1 through 7 without duplicate day numbers.
- Use is_rest_day=true with an empty exercises list for recovery days.
- Provide sensible sets, reps and rest_seconds for each exercise.

Return one JSON object matching this schema exactly:
{json.dumps(FitnessPlan.model_json_schema(), ensure_ascii=False, indent=2)}"""
