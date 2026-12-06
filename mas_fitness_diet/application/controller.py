"""Application request lifecycle (HLD Part II, section 34)."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from graph.workflow import run_workflow
from schemas.user_profile import UserProfile
from services.calculations import calculate_metrics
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
    profile_data: Any, llm_service: LLMService | None = None
) -> ReportResponse:
    """Validate, orchestrate and return an in-memory PDF or a safe error."""

    request_id = str(uuid4())
    try:
        profile = _validate_input(profile_data)
        validate_eligibility(profile)  # always before any LLM call
        metrics = calculate_metrics(profile)

        state: dict[str, Any] = {
            "request_id": request_id,
            "user_profile": profile.model_dump(mode="json"),
            "calculated_metrics": metrics.model_dump(mode="json"),
            "retry_count": 0,
            "workflow_status": "initialized",
        }
        result = run_workflow(state, llm_service=llm_service)
        status = result.get("workflow_status")

        if status == "success":
            pdf_bytes = result.get("pdf_bytes") or b""
            if not pdf_bytes:
                raise ReportGenerationError("PDF bytes were missing")
            return ReportResponse(
                success=True,
                message="Your personalized plan is ready to download.",
                pdf_bytes=pdf_bytes,
                request_id=request_id,
            )

        if status == "safety_stop":
            error = SafetyStopError()
            return ReportResponse(
                success=False,
                message=error.detail,
                error_code=error.error_code,
                request_id=request_id,
            )

        if status == "failed":
            error = WorkflowExecutionError()
            return ReportResponse(
                success=False,
                message=error.detail,
                error_code=error.error_code,
                request_id=request_id,
            )

        raise WorkflowExecutionError("workflow ended without a terminal status")

    except EXPECTED_ERRORS as exc:
        logger.warning(
            "report_request_failed error_code=%s exception=%s",
            getattr(exc, "error_code", "INTERNAL_ERROR"),
            type(exc).__name__,
            extra={
                "request_id": request_id,
                "error_code": getattr(exc, "error_code", "INTERNAL_ERROR"),
            },
        )
        return ReportResponse(
            success=False,
            message=getattr(exc, "detail", MasError().detail),
            error_code=getattr(exc, "error_code", "INTERNAL_ERROR"),
            request_id=request_id,
        )
    except Exception:
        # No stack traces, prompts, profile data or secrets reach the UI.
        logger.exception(
            "report_request_unexpected_error error_code=INTERNAL_ERROR",
            extra={"request_id": request_id},
        )
        return ReportResponse(
            success=False,
            message=MasError().detail,
            error_code=MasError.error_code,
            request_id=request_id,
        )
