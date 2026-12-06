"""Per-request shared state (HLD Part II, section 24).

State is initialized once per request, holds only JSON-compatible data,
never contains secrets, and is discarded when the request completes.
"""

from __future__ import annotations

from typing import Any, TypedDict


class FitnessDietState(TypedDict, total=False):
    request_id: str
    user_profile: dict[str, Any]
    calculated_metrics: dict[str, Any]
    profile_analysis: dict[str, Any]
    safety_assessment: dict[str, Any]
    nutrition_plan: dict[str, Any] | None
    fitness_plan: dict[str, Any] | None
    report_data: dict[str, Any]
    validation_result: dict[str, Any]
    retry_count: int
    workflow_status: str
    pdf_bytes: bytes
    error: str | None
