"""Semantic validation agent (HLD Part II, section 30).

Deterministic validation in ``services/validation_service.py`` remains
authoritative for hard constraints. This agent supplements it with a
consistency review and is non-fatal when the LLM is unavailable.
"""

from __future__ import annotations

from prompts.validation_prompt import SYSTEM_PROMPT, build_user_prompt
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from schemas.validation import ValidationResult
from services.llm_service import LLMService
from utils.exceptions import (
    AgentExecutionError,
    ConfigurationError,
    LLMServiceError,
    StructuredOutputError,
)


def run_semantic_validation(
    llm: LLMService,
    profile: UserProfile,
    nutrition: NutritionPlan | None,
    fitness: FitnessPlan | None,
    safety: SafetyAssessment,
) -> ValidationResult:
    """Ask the LLM for a structured consistency review."""

    try:
        return llm.generate_structured(
            SYSTEM_PROMPT,
            build_user_prompt(profile, nutrition, fitness, safety),
            ValidationResult,
        )
    except (ConfigurationError, LLMServiceError, StructuredOutputError):
        raise
    except Exception as exc:
        raise AgentExecutionError("Semantic validation could not be completed.") from exc
