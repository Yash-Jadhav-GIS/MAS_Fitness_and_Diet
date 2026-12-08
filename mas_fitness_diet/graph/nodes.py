"""LangGraph node implementations (HLD Part II, sections 31 and 32)."""

from __future__ import annotations

from datetime import date
from typing import Any

from agents.fitness_agent import run_fitness_generation
from agents.nutrition_agent import run_nutrition_generation
from agents.profile_agent import run_profile_analysis
from agents.validation_agent import run_semantic_validation
from schemas.fitness import FitnessPlan
from schemas.nutrition import NutritionPlan
from schemas.profile_analysis import ProfileAnalysis
from schemas.report import ReportData
from schemas.safety import SafetyAssessment
from schemas.user_profile import UserProfile
from schemas.validation import ValidationResult
from services.calculations import calculate_metrics
from services.llm_service import LLMService
from services.pdf_generator import generate_pdf
from services.report_builder import build_report_data
from services.safety_service import assess_safety, build_safety_guidance
from services.validation_service import (
    merge_semantic_findings,
    split_feedback_by_agent,
    validate_outputs,
)
from utils.exceptions import (
    AgentExecutionError,
    ConfigurationError,
    LLMServiceError,
    StructuredOutputError,
)
from utils.logging_config import get_logger

logger = get_logger("graph.nodes")

SEMANTIC_SKIPPABLE = (
    ConfigurationError,
    LLMServiceError,
    StructuredOutputError,
    AgentExecutionError,
)


def _profile(state: dict[str, Any]) -> UserProfile:
    return UserProfile.model_validate(state["user_profile"])


def _analysis(state: dict[str, Any]) -> ProfileAnalysis | None:
    value = state.get("profile_analysis")
    return ProfileAnalysis.model_validate(value) if value else None


def _safety(state: dict[str, Any]) -> SafetyAssessment:
    return SafetyAssessment.model_validate(
        state["safety_assessment"] or {"risk_level": "standard"}
    )


def _nutrition(state: dict[str, Any]) -> NutritionPlan | None:
    value = state.get("nutrition_plan")
    return NutritionPlan.model_validate(value) if value else None


def _fitness(state: dict[str, Any]) -> FitnessPlan | None:
    value = state.get("fitness_plan")
    return FitnessPlan.model_validate(value) if value else None


def calculations_node(state: dict[str, Any]) -> dict[str, Any]:
    """Recompute deterministic metrics from the validated profile."""
    raw_date = state.get("generated_on")
    generated_on = date.fromisoformat(raw_date) if raw_date else None
    metrics = calculate_metrics(
        _profile(state),
        generated_on=generated_on,
        reported_weight_kg=state.get("reported_weight_kg"),
        previous_target_kcal=state.get("previous_target_kcal"),
    )
    return {"calculated_metrics": metrics.model_dump(mode="json")}


def profile_analysis_node(
    state: dict[str, Any], llm_service: LLMService | None = None
) -> dict[str, Any]:
    llm = llm_service or LLMService()
    analysis = run_profile_analysis(llm, _profile(state), _metrics(state))
    return {"profile_analysis": analysis.model_dump(mode="json")}


def _metrics(state: dict[str, Any]):
    from schemas.metrics import CalculatedMetrics

    return CalculatedMetrics.model_validate(state["calculated_metrics"])


def safety_assessment_node(state: dict[str, Any]) -> dict[str, Any]:
    """Apply deterministic safety rules and flag a stop condition."""

    assessment = assess_safety(_profile(state), _analysis(state))
    payload: dict[str, Any] = {"safety_assessment": assessment.model_dump(mode="json")}
    if assessment.risk_level == "stop":
        payload.update(
            {
                "workflow_status": "safety_stop",
                "error": "A safety rule requires stopping before generation.",
            }
        )
    return payload


def nutrition_node(
    state: dict[str, Any], llm_service: LLMService | None = None
) -> dict[str, Any]:
    """Generate the nutrition plan when it is allowed."""

    safety = _safety(state)
    if not safety.allow_nutrition_generation:
        return {"nutrition_plan": None}

    llm = llm_service or LLMService()
    validation = state.get("validation_result") or {}
    feedback = list(validation.get("errors", [])) if validation else []
    _, nutrition_feedback = split_feedback_by_agent(feedback)
    plan = run_nutrition_generation(
        llm,
        _profile(state),
        _metrics(state),
        _analysis(state),  # type: ignore[arg-type]
        safety,
        build_safety_guidance(safety, _profile(state)),
        correction_feedback=nutrition_feedback or None,
    )
    return {"nutrition_plan": plan.model_dump(mode="json")}


def fitness_node(
    state: dict[str, Any], llm_service: LLMService | None = None
) -> dict[str, Any]:
    """Generate the workout plan when it is allowed."""

    safety = _safety(state)
    if not safety.allow_fitness_generation:
        return {"fitness_plan": None}

    llm = llm_service or LLMService()
    validation = state.get("validation_result") or {}
    feedback = list(validation.get("errors", [])) if validation else []
    fitness_feedback, _ = split_feedback_by_agent(feedback)
    plan = run_fitness_generation(
        llm,
        _profile(state),
        _metrics(state),
        _analysis(state),  # type: ignore[arg-type]
        safety,
        build_safety_guidance(safety, _profile(state)),
        correction_feedback=fitness_feedback or None,
    )
    return {"fitness_plan": plan.model_dump(mode="json")}


def aggregator_node(state: dict[str, Any]) -> dict[str, Any]:
    """Combine validated agent outputs into the report data object."""

    report = build_report_data(state)
    return {"report_data": report.model_dump(mode="json")}


def validation_node(
    state: dict[str, Any], llm_service: LLMService | None = None
) -> dict[str, Any]:
    """Run authoritative deterministic checks plus optional semantic review."""

    profile = _profile(state)
    safety = _safety(state)
    raw_date = state.get("generated_on")
    generated_on = date.fromisoformat(raw_date) if raw_date else None
    deterministic = validate_outputs(
        profile,
        _nutrition(state),
        _fitness(state),
        safety,  # type: ignore[arg-type]
        generated_on=generated_on,
    )

    semantic: ValidationResult | None = None
    llm = llm_service or LLMService()
    try:
        semantic = run_semantic_validation(
            llm,
            profile,
            _nutrition(state),
            _fitness(state),  # type: ignore[arg-type]
            safety,
        )
    except SEMANTIC_SKIPPABLE as exc:
        logger.warning(
            "STEP WARNING request_id=%s step=semantic_validation status=skipped "
            "exception=%s",
            state.get("request_id", "unknown"),
            type(exc).__name__,
        )

    result = merge_semantic_findings(deterministic, semantic)
    logger.info(
        "VALIDATION RESULT request_id=%s is_valid=%s retryable=%s "
        "retry_count=%s deterministic_failed_checks=%s semantic_error_count=%s",
        state.get("request_id", "unknown"),
        result.is_valid,
        result.retryable,
        state.get("retry_count", 0),
        ",".join(deterministic.failed_checks) or "none",
        len(semantic.errors) if semantic else 0,
    )
    return {"validation_result": result.model_dump(mode="json")}


def correction_node(
    state: dict[str, Any], llm_service: LLMService | None = None
) -> dict[str, Any]:
    """Regenerate only the branches with recoverable findings."""

    llm = llm_service or LLMService()
    safety = _safety(state)
    result = ValidationResult.model_validate(state.get("validation_result") or {})
    errors = result.errors
    nutrition_errors, fitness_errors = split_feedback_by_agent(errors)
    feedback = nutrition_errors + fitness_errors or errors

    profile = _profile(state)
    metrics = _metrics(state)
    analysis = _analysis(state)
    guidance = build_safety_guidance(safety, profile)

    updated: dict[str, Any] = {"retry_count": int(state.get("retry_count", 0)) + 1}

    if safety.allow_nutrition_generation and nutrition_errors:
        plan = run_nutrition_generation(
            llm,
            profile,
            metrics,
            analysis,  # type: ignore[arg-type]
            safety,
            guidance,
            correction_feedback=nutrition_errors,
        )
        updated["nutrition_plan"] = plan.model_dump(mode="json")

    if safety.allow_fitness_generation and fitness_errors:
        plan = run_fitness_generation(
            llm,
            profile,
            metrics,
            analysis,  # type: ignore[arg-type]
            safety,
            guidance,
            correction_feedback=fitness_errors,
        )
        updated["fitness_plan"] = plan.model_dump(mode="json")

    # If findings could not be attributed to one branch, regenerate both.
    if not nutrition_errors and not fitness_errors:
        if safety.allow_nutrition_generation:
            plan = run_nutrition_generation(
                llm,
                profile,
                metrics,
                analysis,  # type: ignore[arg-type]
                safety,
                guidance,
                correction_feedback=feedback,
            )
            updated["nutrition_plan"] = plan.model_dump(mode="json")
        if safety.allow_fitness_generation:
            plan = run_fitness_generation(
                llm,
                profile,
                metrics,
                analysis,  # type: ignore[arg-type]
                safety,
                guidance,
                correction_feedback=feedback,
            )
            updated["fitness_plan"] = plan.model_dump(mode="json")

    candidate = {**state, **updated}
    updated["report_data"] = build_report_data(candidate).model_dump(mode="json")
    logger.info(
        "CORRECTION ATTEMPT request_id=%s attempt=%s",
        state.get("request_id", "unknown"),
        updated["retry_count"],
    )
    return updated


def pdf_generator_node(state: dict[str, Any]) -> dict[str, Any]:
    """Render the in-memory PDF only after successful validation."""

    report = ReportData.model_validate(state["report_data"])
    buffer = generate_pdf(report)
    return {
        "pdf_bytes": buffer.getvalue(),
        "workflow_status": "success",
        "error": None,
    }


def safety_stop_node(state: dict[str, Any]) -> dict[str, Any]:
    """Terminal path for safety stops — no plan and no PDF are produced."""

    return {
        "workflow_status": "safety_stop",
        "error": "Generation stopped by a safety rule.",
        "pdf_bytes": b"",
    }


def validation_failed_node(state: dict[str, Any]) -> dict[str, Any]:
    """Terminal path after the bounded correction budget is exhausted."""

    return {
        "workflow_status": "failed",
        "error": "The generated plan could not be validated.",
        "pdf_bytes": b"",
    }
