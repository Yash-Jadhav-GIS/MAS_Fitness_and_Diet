"""Profile analysis agent (HLD Part II, section 26)."""

from __future__ import annotations

import json

from prompts.profile_prompt import SYSTEM_PROMPT, build_user_prompt
from schemas.metrics import CalculatedMetrics
from schemas.profile_analysis import ProfileAnalysis
from schemas.user_profile import UserProfile
from services.llm_service import LLMService
from utils.exceptions import (
    AgentExecutionError,
    ConfigurationError,
    LLMServiceError,
    StructuredOutputError,
)


def run_profile_analysis(
    llm: LLMService,
    profile: UserProfile,
    metrics: CalculatedMetrics,
) -> ProfileAnalysis:
    """Return a structured analysis of the validated profile."""

    try:
        return llm.generate_structured(
            SYSTEM_PROMPT,
            build_user_prompt(profile, metrics),
            ProfileAnalysis,
        )
    except (ConfigurationError, LLMServiceError, StructuredOutputError):
        raise
    except Exception as exc:
        raise AgentExecutionError("Profile analysis could not be completed.") from exc


def build_correction_prompt(
    profile: UserProfile,
    metrics: CalculatedMetrics,
    findings: list[str],
) -> str:
    """Prompt used to re-run analysis during a bounded correction attempt."""

    prompt = build_user_prompt(profile, metrics)
    return prompt + "\n\nCORRECTION REQUIRED - address these findings:\n" + json.dumps(
        findings, ensure_ascii=False, indent=2
    )
