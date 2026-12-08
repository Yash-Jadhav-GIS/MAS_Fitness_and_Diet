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

    def humanize(raw: Any) -> str:
        text = getattr(raw, "value", raw)
        return str(text).replace("_", " ").title() if text is not None else "Not specified"

    def value(field: str):
        raw = getattr(profile, field)
        return getattr(raw, "value", raw)

    def joined(field: str) -> str:
        items = getattr(profile, field)
        return ", ".join(items) if items else "Not reported"

    measurements = profile.body_measurements
    measurement_text = (
        ", ".join(
            f"{name.replace('_cm', '')}: {getattr(measurements, name)} cm"
            for name in ("chest_cm", "waist_cm", "belly_cm", "thigh_cm", "neck_cm", "hip_cm")
            if getattr(measurements, name) is not None
        )
        if measurements
        else ""
    )
    activity_text = (
        ", ".join(humanize(item) for item in profile.activity_types)
        if profile.activity_types
        else humanize(profile.workout_preference)
    )

    profile_details: dict[str, Any] = {
        "Age": profile.age,
        "Date of birth": profile.date_of_birth.isoformat() if profile.date_of_birth else "Not reported",
        "Gender": humanize(profile.gender),
        "Location": profile.location,
        "Canonical city": (
            f"{profile.city.name}, {profile.city.country} "
            f"({profile.city.latitude}, {profile.city.longitude})"
            if profile.city
            else "Not reported"
        ),
        "Height (cm)": profile.height_cm,
        "Current weight (kg)": profile.weight_kg,
        "Target weight (kg)": value("target_weight_kg") or "Not specified",
        "Activity level": humanize(profile.activity_level),
        "Activity types": activity_text,
        "Workout preference": humanize(profile.workout_preference),
        "Experience level": humanize(profile.experience_level),
        "Available workout days": profile.workout_days,
        "Session duration": humanize(profile.workout_duration),
        "Body measurements": measurement_text or "Not reported",
        "Goal mode": humanize(profile.goal_mode),
        "Food preference": humanize(profile.food_preference),
        "Cuisine preference": humanize(profile.cuisine_preference),
        "Meals per day": profile.meals_per_day,
        "Budget": humanize(profile.budget),
        "Medical conditions": joined("medical_conditions"),
        "Allergies": joined("allergies"),
        "Medications": profile.medications or "Not reported",
        "Physical limitations": joined("physical_limitations"),
        "Dietary restrictions": joined("dietary_restrictions"),
        "Foods to avoid": joined("foods_to_avoid"),
    }

    return ReportData(
        request_id=str(state.get("request_id", "")),
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        full_name=profile.full_name,
        fitness_goal=getattr(profile.fitness_goal, "value", profile.fitness_goal),
        profile_summary=" ".join(summary_parts),
        metrics=metrics,
        profile=profile.model_dump(mode="json"),
        nutrition=nutrition,
        fitness=fitness,
        safety_notes=list(dict.fromkeys(note for note in safety_notes if note)),
        general_recommendations=list(dict.fromkeys(recommendations)),
        profile_details=profile_details,
        is_partial=(nutrition is None) != (fitness is None),
        disclaimer=DISCLAIMER,
    )
