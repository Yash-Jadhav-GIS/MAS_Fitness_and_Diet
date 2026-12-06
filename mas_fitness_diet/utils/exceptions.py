"""Application exception hierarchy.

Exceptions never carry raw prompts, personal health data or API keys.
They expose a stable ``error_code`` that the UI can translate into a
friendly message, while the full detail is safe to log internally.
"""

from __future__ import annotations


class MasError(Exception):
    """Base class for all expected application failures."""

    default_message = "We could not create your plan right now. Please try again."
    error_code = "INTERNAL_ERROR"
    retryable = False

    def __init__(self, message: str | None = None, *, error_code: str | None = None):
        self.detail = message or self.default_message
        self.error_code = error_code or self.error_code
        super().__init__(self.detail)


class ConfigurationError(MasError):
    """Required runtime configuration (for example the Groq key) is missing."""

    default_message = "The AI service is not configured yet. Please contact the administrator."
    error_code = "NOT_CONFIGURED"


class InputValidationError(MasError):
    """Submitted profile data failed schema validation."""

    default_message = "Please check the highlighted fields and submit again."
    error_code = "INVALID_INPUT"


class EligibilityError(MasError):
    """User is not eligible for the service (age below 18)."""

    default_message = "This service is available only to adults aged 18 and above."
    error_code = "AGE_ELIGIBILITY"


class SafetyStopError(MasError):
    """A safety rule requires that no personalized plan be generated."""

    default_message = (
        "We cannot generate a personalized plan for the information you provided. "
        "Please consult a qualified health professional for individual guidance."
    )
    error_code = "SAFETY_STOP"


class LLMServiceError(MasError):
    """The Groq API call failed after bounded transport retries."""

    default_message = "The AI service is temporarily unavailable. Please try again shortly."
    error_code = "LLM_UNAVAILABLE"
    retryable = True


class AgentExecutionError(MasError):
    """An agent failed while performing its task."""

    default_message = "A planning step could not be completed. Please try again."
    error_code = "AGENT_FAILED"
    retryable = True


class StructuredOutputError(MasError):
    """An LLM response was not valid JSON or did not match its contract."""

    default_message = "The AI response could not be validated. Retrying with stricter instructions."
    error_code = "INVALID_OUTPUT"
    retryable = True


class WorkflowExecutionError(MasError):
    """The LangGraph workflow ended in an unexpected state."""

    default_message = "The planning workflow did not complete successfully."
    error_code = "WORKFLOW_FAILED"


class ReportGenerationError(MasError):
    """PDF rendering failed or produced empty bytes."""

    default_message = "We could not build your report. Please try again."
    error_code = "PDF_FAILED"
