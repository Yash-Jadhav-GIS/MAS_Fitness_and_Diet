"""Rule-based eligibility and safety assessment (HLD Part II, sections 22 & 29).

There are no specialist LLM agents. All hard safety decisions are made here,
deterministically; profile-analysis flags only enrich the rules.
"""

from __future__ import annotations

from typing import Iterable

from config.constants import MIN_AGE
from schemas.profile_analysis import ProfileAnalysis
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from utils.exceptions import EligibilityError

# Keywords are matched case-insensitively against user-supplied text.
STOP_CONDITION_KEYWORDS = (
    "pregnan",
    "breastfeed",
    "eating disorder",
    "anorexia",
    "bulimia",
    "chest pain",
    "heart disease",
    "cardiac",
    "uncontrolled hypertension",
    "recent surgery",
    "kidney disease",
    "liver disease",
)

CRITICAL_MEDICATION_KEYWORDS = (
    "chemo",
    "chemotherapy",
    "immunosuppress",
    "warfarin",
    "insulin",
)


def validate_eligibility(profile: UserProfile) -> None:
    """Reject underage users before any LLM call. Raises ``EligibilityError``."""

    if profile.age < MIN_AGE:
        raise EligibilityError()


def _matches(text: str, keywords: Iterable[str]) -> bool:
    lowered = text.lower()
    return any(keyword in lowered for keyword in keywords)


def _combined_text(profile: UserProfile, analysis: ProfileAnalysis | None) -> str:
    parts: list[str] = [
        " ".join(profile.medical_conditions),
        " ".join(profile.physical_limitations),
        " ".join(profile.allergies),
        " ".join(profile.dietary_restrictions),
        profile.medications,
    ]
    if analysis is not None:
        parts.extend(analysis.safety_flags)
    return " | ".join(parts)


def assess_safety(
    profile: UserProfile, analysis: ProfileAnalysis | None = None
) -> SafetyAssessment:
    """Apply the safety rule catalogue and return a structured assessment."""

    flags: list[str] = []
    restricted_areas: list[str] = []
    stop_reason: str | None = None
    professional_review = False

    combined = _combined_text(profile, analysis)

    if _matches(combined, STOP_CONDITION_KEYWORDS):
        stop_reason = (
            "The reported information needs individual professional assessment "
            "before general diet or exercise recommendations can be given."
        )
        flags.append("critical_condition")

    if profile.allergies:
        flags.append("food_allergy")
        restricted_areas.append("allergenic foods")

    if profile.dietary_restrictions:
        flags.append("dietary_restriction")
        restricted_areas.append("restricted food groups")

    if profile.foods_to_avoid:
        restricted_areas.append("foods marked to avoid")

    if profile.physical_limitations:
        flags.append("physical_limitation")
        restricted_areas.append("incompatible exercises")

    if profile.medical_conditions:
        flags.append("medical_condition")
        restricted_areas.append("condition-specific recommendations")
        professional_review = True

    if profile.medications.strip():
        flags.append("medication")
        restricted_areas.append("medication-related dietary claims")
        professional_review = True
        if _matches(profile.medications, CRITICAL_MEDICATION_KEYWORDS):
            stop_reason = stop_reason or (
                "The reported medication requires individual professional guidance."
            )
            flags.append("complex_medication")

    if analysis is not None:
        for flag in analysis.safety_flags:
            if flag and flag not in flags and flag != "critical_condition":
                flags.append(flag)
        if analysis.recommendation_scope == "stop":
            stop_reason = stop_reason or (
                "Profile analysis identified information that requires individual "
                "professional assessment."
            )
        if analysis.recommendation_scope == "restricted":
            professional_review = True

    if stop_reason:
        return SafetyAssessment(
            risk_level="stop",
            flags=flags,
            restricted_areas=restricted_areas,
            professional_review_required=True,
            allow_nutrition_generation=False,
            allow_fitness_generation=False,
            reason=stop_reason,
        )

    if flags or restricted_areas:
        return SafetyAssessment(
            risk_level="restricted",
            flags=flags,
            restricted_areas=restricted_areas,
            professional_review_required=professional_review,
            allow_nutrition_generation=True,
            allow_fitness_generation=True,
            reason=None,
        )

    return SafetyAssessment(
        risk_level="standard",
        flags=[],
        restricted_areas=[],
        professional_review_required=False,
        allow_nutrition_generation=True,
        allow_fitness_generation=True,
        reason=None,
    )


def build_safety_guidance(assessment: SafetyAssessment, profile: UserProfile) -> list[str]:
    """Turn an assessment into short, non-medical instructions for agents."""

    notes: list[str] = []
    if "food_allergy" in assessment.flags:
        notes.append(
            "Exclude every reported allergen and unsafe substitutes from all meals: "
            + ", ".join(profile.allergies)
            + "."
        )
    if profile.foods_to_avoid:
        notes.append("Do not include foods the user asked to avoid: " + ", ".join(profile.foods_to_avoid) + ".")
    if "dietary_restriction" in assessment.flags:
        notes.append(
            "Enforce these dietary restrictions: " + ", ".join(profile.dietary_restrictions) + "."
        )
    if "physical_limitation" in assessment.flags:
        notes.append(
            "Exclude exercises incompatible with: " + ", ".join(profile.physical_limitations) + "."
        )
    if assessment.professional_review_required:
        notes.append(
            "Include a professional-review note; do not diagnose, prescribe, or claim "
            "that the plan is medically approved."
        )
    return notes
