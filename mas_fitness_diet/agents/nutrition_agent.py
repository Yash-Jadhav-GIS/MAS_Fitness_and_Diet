"""Nutrition generation agent (HLD Part II, section 27)."""

from __future__ import annotations

import json

from prompts.nutrition_prompt import SYSTEM_PROMPT, build_user_prompt
from schemas.metrics import CalculatedMetrics
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from services.llm_service import LLMService
from utils.exceptions import (
    AgentExecutionError,
    ConfigurationError,
    LLMServiceError,
    StructuredOutputError,
)


def run_nutrition_generation(
    llm: LLMService,
    profile: UserProfile,
    metrics: CalculatedMetrics,
    analysis: ProfileAnalysis,
    safety: SafetyAssessment,
    safety_guidance: list[str],
    correction_feedback: list[str] | None = None,
) -> NutritionPlan:
    """Generate a schema-compliant four-table nutrition plan."""

    prompt = build_user_prompt(profile, metrics, analysis, safety_guidance)
    if correction_feedback:
        prompt += (
            "\n\nCORRECTION REQUIRED - fix these validation findings without "
            "changing unrelated parts:\n"
            + json.dumps(correction_feedback, ensure_ascii=False, indent=2)
        )

    try:
        return llm.generate_structured(SYSTEM_PROMPT, prompt, NutritionPlan)
    except (ConfigurationError, LLMServiceError, StructuredOutputError):
        raise
    except Exception as exc:
        raise AgentExecutionError("Nutrition plan generation failed.") from exc
