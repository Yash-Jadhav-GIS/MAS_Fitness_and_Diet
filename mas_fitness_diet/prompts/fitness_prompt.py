"""Workout generation prompt with unit-aware, full-body prescriptions."""

from __future__ import annotations

import json

from prompts import profile_subset
from schemas.fitness import FitnessPlan
from schemas.metrics import CalculatedMetrics
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile

FITNESS_FIELDS = (
    "fitness_goal",
    "activity_level",
    "workout_preference",
    "activity_types",
    "experience_level",
    "workout_days",
    "workout_duration",
    "physical_limitations",
    "body_measurements",
)

SYSTEM_PROMPT = """You are the workout component of an informational fitness planner for adults.
Create a varied weekly training schedule matched to the user's goal, activity types, experience,
available days and session length. Never diagnose, prescribe treatment, or claim medical approval.
Respect reported physical limitations. Include warm-up, cool-down and recovery guidance. Do not
invent equipment the user does not have. Respond with JSON only, no fences."""


def build_user_prompt(
    profile: UserProfile,
    metrics: CalculatedMetrics,
    analysis: ProfileAnalysis,
    safety_guidance: list[str],
) -> str:
    relevant = profile_subset(profile, FITNESS_FIELDS)
    return f"""Create a weekly workout plan for this adult user.

RELEVANT PROFILE FIELDS:
{json.dumps(relevant, ensure_ascii=False, indent=2)}

CALCULATED ESTIMATES (reference only, not clinical values):
{json.dumps(metrics.model_dump(mode="json"), ensure_ascii=False, indent=2)}

PROFILE ANALYSIS:
{json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False, indent=2)}

MANDATORY SAFETY GUIDANCE:
{json.dumps(safety_guidance, ensure_ascii=False, indent=2)}

Rules:
- Number weekly entries 1 through 7 without duplicates. Use exactly {profile.workout_days}
  training days; the rest are rest days with no exercises.
- Across all training days cover the full body (chest, back, legs, shoulders, core) and add
  cardio where appropriate for the chosen activity types.
- Training environment: {relevant.get("workout_preference")}. Activity types: {relevant.get("activity_types")}.
- Vary exercises between users and between days; do not repeat one generic session every day.
- Every exercise needs a unit-aware prescription: `unit="reps"` with a `rep_range` such as
  "6-8" or "10/leg"; `unit="seconds"` or "duration" with `duration_seconds` and `intensity`
  for cardio; `unit="bodyweight"` with a `rep_range` or `duration_seconds`. Use `weight_range`
  and an optional short `why` note where useful. Never output a bare integer `reps`.
- If body-fat estimates are supplied, use them only to emphasise appropriate training emphasis,
  never as a diagnosis.

Return one JSON object matching this schema exactly:
{json.dumps(FitnessPlan.model_json_schema(), ensure_ascii=False, indent=2)}"""
