"""Validation result contract shared by the validator and correction loop."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ValidationResult(BaseModel):
    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    retryable: bool = False
    failed_checks: list[str] = Field(default_factory=list)
