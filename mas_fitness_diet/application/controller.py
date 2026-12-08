"""Application request lifecycle (HLD Part II, section 34)."""

from __future__ import annotations

from datetime import date
from time import perf_counter
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from graph.workflow import run_workflow
from schemas.report import ReportData
from schemas.user_profile import GoalMode, UserProfile
from services.calculations import calculate_metrics
from services.goal_service import choose_goal
from services.llm_service import LLMService
from services.safety_service import validate_eligibility
from utils.exceptions import (
    AgentExecutionError,
    ConfigurationError,
    EligibilityError,
    InputValidationError,
    LLMServiceError,
    MasError,
    ReportGenerationError,
    SafetyStopError,
    StructuredOutputError,
    WorkflowExecutionError,
)
from utils.logging_config import get_logger

logger = get_logger("controller")

EXPECTED_ERRORS = (
    InputValidationError,
    EligibilityError,
    ConfigurationError,
    SafetyStopError,
    LLMServiceError,
    StructuredOutputError,
    AgentExecutionError,
    WorkflowExecutionError,
    ReportGenerationError,
)


class ReportResponse(BaseModel):
    """Safe response returned to the UI; never contains internal details."""

    success: bool
    message: str
    pdf_bytes: bytes | None = None
    error_code: str | None = None
    request_id: str | None = None
    summary: str | None = None
    report_data: dict[str, Any] | None = None


def _validate_input(profile_data: Any) -> UserProfile:
    if isinstance(profile_data, UserProfile):
        return profile_data
    try:
        return UserProfile.model_validate(profile_data)
    except ValidationError as exc:
        # Only field names and error types are exposed – never submitted values.
        fields = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in exc.errors()[:5]
        )
        raise InputValidationError(f"Please check: {fields}") from exc


def generate_user_report(
    profile_data: Any,
    llm_service: LLMService | None = None,
    on_step=None,
    generated_on: date | None = None,
    reported_weight_kg: float | None = None,
    previous_target_kcal: float | None = None,
) -> ReportResponse:
    """Validate, orchestrate and return an in-memory PDF or a safe error."""

    request_id = str(uuid4())
    generated_on = generated_on or date.today()
    request_started = perf_counter()
    stage = "input_validation"
    logger.info("REQUEST START request_id=%s stage=%s", request_id, stage)
    try:
        profile = _validate_input(profile_data)
        logger.info(
            "REQUEST STEP COMPLETE request_id=%s stage=%s", request_id, stage
        )

        stage = "eligibility"
        logger.info("REQUEST STEP START request_id=%s stage=%s", request_id, stage)
        validate_eligibility(profile)  # always before any LLM call
        logger.info(
            "REQUEST STEP COMPLETE request_id=%s stage=%s", request_id, stage
        )

        if profile.goal_mode == GoalMode.ai:
            stage = "goal_selection"
            logger.info("REQUEST STEP START request_id=%s stage=%s", request_id, stage)
            suggestion = choose_goal(llm_service or LLMService(), profile, generated_on)
            profile = UserProfile.model_validate(
                {
                    **profile.model_dump(mode="json"),
                    "fitness_goal": suggestion.fitness_goal.value,
                }
            )
            logger.info(
                "REQUEST STEP COMPLETE request_id=%s stage=%s",
                request_id,
                stage,
            )

        stage = "calculations"
        logger.info("REQUEST STEP START request_id=%s stage=%s", request_id, stage)
        metrics = calculate_metrics(
            profile, generated_on, reported_weight_kg, previous_target_kcal
        )
        logger.info(
            "REQUEST STEP COMPLETE request_id=%s stage=%s", request_id, stage
        )

        state: dict[str, Any] = {
            "request_id": request_id,
            "generated_on": generated_on.isoformat(),
            "user_profile": profile.model_dump(mode="json"),
            "calculated_metrics": metrics.model_dump(mode="json"),
            "reported_weight_kg": reported_weight_kg,
            "previous_target_kcal": previous_target_kcal,
            "retry_count": 0,
            "workflow_status": "initialized",
        }
        stage = "workflow"
        logger.info("WORKFLOW START request_id=%s", request_id)
        result = run_workflow(state, llm_service=llm_service, on_step=on_step)
        status = result.get("workflow_status")

        if status == "success":
            stage = "report"
            pdf_bytes = result.get("pdf_bytes") or b""
            if not pdf_bytes:
                raise ReportGenerationError("PDF bytes were missing")

            summary: str | None = None
            report_state = result.get("report_data")
            if report_state:
                report = ReportData.model_validate(report_state)
                parts = [f"Goal: {report.fitness_goal}"]
                if report.metrics.get("bmi") is not None:
                    parts.append(
                        f"BMI: {report.metrics['bmi']} ({report.metrics.get('bmi_category', '—')})"
                    )
                if report.nutrition is not None:
                    parts.append("four meal tables with ten options each")
                if report.fitness is not None:
                    parts.append("weekly workout plan")
                if report.is_partial:
                    parts.append("partial plan — some sections were not generated")
                summary = " · ".join(parts)

            duration_ms = round((perf_counter() - request_started) * 1000)
            logger.info(
                "REQUEST COMPLETE request_id=%s status=success duration_ms=%s "
                "pdf_bytes=%s",
                request_id,
                duration_ms,
                len(pdf_bytes),
            )
            return ReportResponse(
                success=True,
                message="Your personalized plan is ready to download.",
                pdf_bytes=pdf_bytes,
                request_id=request_id,
                summary=summary,
                report_data=report.model_dump(mode="json") if report_state else None,
            )

        if status == "safety_stop":
            error = SafetyStopError()
            logger.warning(
                "REQUEST COMPLETE request_id=%s status=safety_stop error_code=%s "
                "duration_ms=%s",
                request_id,
                error.error_code,
                round((perf_counter() - request_started) * 1000),
            )
            return ReportResponse(
                success=False,
                message=error.detail,
                error_code=error.error_code,
                request_id=request_id,
            )

        if status == "failed":
            error = WorkflowExecutionError()
            validation_result = result.get("validation_result") or {}
            logger.error(
                "REQUEST COMPLETE request_id=%s status=failed "
                "reason=plan_validation_failed error_code=%s retry_count=%s "
                "validation_error_count=%s duration_ms=%s",
                request_id,
                error.error_code,
                result.get("retry_count", 0),
                len(validation_result.get("errors", [])),
                round((perf_counter() - request_started) * 1000),
            )
            return ReportResponse(
                success=False,
                message=error.detail,
                error_code=error.error_code,
                request_id=request_id,
            )

        raise WorkflowExecutionError("workflow ended without a terminal status")

    except EXPECTED_ERRORS as exc:
        logger.warning(
            "REQUEST ERROR request_id=%s stage=%s error_code=%s exception=%s "
            "duration_ms=%s",
            request_id,
            stage,
            getattr(exc, "error_code", "INTERNAL_ERROR"),
            type(exc).__name__,
            round((perf_counter() - request_started) * 1000),
        )
        return ReportResponse(
            success=False,
            message=getattr(exc, "detail", MasError().detail),
            error_code=getattr(exc, "error_code", "INTERNAL_ERROR"),
            request_id=request_id,
        )
    except Exception as exc:
        # No stack traces, prompts, profile data or secrets reach the UI or logs.
        logger.error(
            "REQUEST ERROR request_id=%s stage=%s error_code=INTERNAL_ERROR "
            "exception=%s duration_ms=%s",
            request_id,
            stage,
            type(exc).__name__,
            round((perf_counter() - request_started) * 1000),
        )
        return ReportResponse(
            success=False,
            message=MasError().detail,
            error_code=MasError.error_code,
            request_id=request_id,
        )
