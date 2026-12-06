"""Convert validated workflow data into a presentation-ready ReportData."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from config.constants import DISCLAIMER
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.report import ReportData
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile


def _model_from_state(value: Any, model):
    """Validate a dict or pass through an already-validated model."""

    if value is None or value == {}:
        return None
    if isinstance(value, model):
        return value
    return model.model_validate(value)


def _metrics_from_state(value: Any) -> dict[str, Any]:
    """Metrics are stored as a JSON-compatible dict in the graph state."""

    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return dict(value)


def build_report_data(state: dict[str, Any]) -> ReportData:
    """Build the report object from a successful LangGraph state."""

    profile: UserProfile = _model_from_state(state["user_profile"], UserProfile)
    metrics = _metrics_from_state(state.get("calculated_metrics"))
    analysis: ProfileAnalysis = _model_from_state(
        state.get("profile_analysis"), ProfileAnalysis
    )
    safety: SafetyAssessment = _model_from_state(
        state.get("safety_assessment"), SafetyAssessment
    )
    nutrition = _model_from_state(state.get("nutrition_plan"), NutritionPlan)
    fitness = _model_from_state(state.get("fitness_plan"), FitnessPlan)

    summary_parts: list[str] = []
    if analysis is not None:
        summary_parts.append(analysis.goal_summary)
        if analysis.missing_information:
            summary_parts.append(
                "Information not supplied: " + ", ".join(analysis.missing_information)
            )
    if not summary_parts:
        summary_parts.append(
            f"General fitness plan for the goal: {getattr(profile.fitness_goal, 'value', profile.fitness_goal)}."
        )

    safety_notes: list[str] = []
    if safety is not None:
        safety_notes.extend(safety.restricted_areas)
        if safety.professional_review_required:
            safety_notes.append("Professional review is recommended before you begin.")
        if safety.reason:
            safety_notes.append(safety.reason)
    if nutrition is not None:
        safety_notes.extend(nutrition.safety_notes)
    if fitness is not None:
        safety_notes.extend(fitness.safety_notes)

    recommendations: list[str] = []
    if nutrition is not None:
        recommendations.extend(nutrition.recommendations)
    if fitness is not None:
        recommendations.extend(fitness.recommendations)

    return ReportData(
        request_id=str(state.get("request_id", "")),
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        full_name=profile.full_name,
        fitness_goal=getattr(profile.fitness_goal, "value", profile.fitness_goal),
        profile_summary=" ".join(summary_parts),
        metrics=metrics,
        nutrition=nutrition,
        fitness=fitness,
        safety_notes=list(dict.fromkeys(note for note in safety_notes if note)),
        general_recommendations=list(dict.fromkeys(recommendations)),
        disclaimer=DISCLAIMER,
    )
