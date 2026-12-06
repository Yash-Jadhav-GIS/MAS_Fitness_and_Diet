"""Conditional routing for the LangGraph workflow."""

from __future__ import annotations

from typing import Any


def route_after_safety(state: dict[str, Any]):
    """Return the generation branches allowed by the safety assessment."""

    safety = state.get("safety_assessment") or {}
    if safety.get("risk_level") == "stop":
        return "safety_stop"

    branches: list[str] = []
    if safety.get("allow_nutrition_generation", True):
        branches.append("nutrition_agent")
    if safety.get("allow_fitness_generation", True):
        branches.append("fitness_agent")
    return branches or "safety_stop"


def route_after_validation(state: dict[str, Any]) -> str:
    """Send valid reports to PDF, recoverable errors to bounded correction."""

    from config.settings import get_settings

    result = state.get("validation_result") or {}
    if result.get("is_valid"):
        return "pdf_generator"

    retry_count = int(state.get("retry_count", 0))
    if result.get("retryable") and retry_count < get_settings().max_correction_attempts:
        return "correction"

    return "validation_failed"
