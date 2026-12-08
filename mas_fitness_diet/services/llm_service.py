"""Shared Groq client wrapper (HLD Part II, section 25).

Transport retries (rate limits, timeouts) are kept separate from content
correction attempts, which are owned by the LangGraph correction loop.
Prompts, raw responses, profile data and API keys are never logged.
"""

from __future__ import annotations

import json
import time
from typing import Any, Type

from pydantic import BaseModel, ValidationError

from config.settings import Settings, get_settings
from utils.exceptions import (
    ConfigurationError,
    LLMServiceError,
    StructuredOutputError,
)
from utils.logging_config import get_logger

TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
TRANSIENT_EXCEPTION_NAMES = (
    "ratelimiterror",
    "apiconnectionerror",
    "apitimeouterror",
    "apiinternalerror",
    "serviceunavailableerror",
    "timeout",
    "connectionerror",
)


def parse_json_response(content: str | None) -> dict[str, Any]:
    """Parse a model response, allowing only harmless markdown fencing."""

    if not content or not content.strip():
        raise StructuredOutputError("empty model response")

    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StructuredOutputError("response was not valid JSON") from exc

    if not isinstance(payload, dict):
        raise StructuredOutputError("response JSON was not an object")
    return payload


def is_transient_error(exc: Exception) -> bool:
    """Identify retryable transport failures without importing provider types."""

    if getattr(exc, "status_code", None) in TRANSIENT_STATUS_CODES:
        return True
    name = type(exc).__name__.lower()
    return any(token in name for token in TRANSIENT_EXCEPTION_NAMES)


class LLMService:
    """Generate and validate structured output through the Groq API."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._logger = get_logger("llm")

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                key = self.settings.require_api_key()
            except ValueError as exc:
                raise ConfigurationError() from exc
            try:
                from groq import Groq  # imported lazily
            except ImportError as exc:  # pragma: no cover - depends on install
                raise ConfigurationError("Groq SDK is not installed") from exc
            self._client = Groq(
                api_key=key,
                timeout=self.settings.request_timeout_seconds,
            )
        return self._client

    def _request_completion(self, system_prompt: str, user_prompt: str) -> str | None:
        client = self._get_client()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        kwargs: dict[str, Any] = {
            "model": self.settings.groq_model,
            "messages": messages,
            "temperature": self.settings.temperature,
            "response_format": {"type": "json_object"},
        }

        try:
            completion = client.chat.completions.create(
                **kwargs,
                max_completion_tokens=self.settings.max_completion_tokens,
            )
        except TypeError:
            # Older Groq SDK releases used ``max_tokens``.
            completion = client.chat.completions.create(
                **kwargs,
                max_tokens=self.settings.max_completion_tokens,
            )

        return completion.choices[0].message.content

    def _request_with_transport_retries(
        self, system_prompt: str, user_prompt: str
    ) -> str | None:
        """Handle rate limits/timeouts only; content errors are handled outside."""

        last_error: Exception | None = None
        for attempt in range(self.settings.max_transport_retries + 1):
            try:
                return self._request_completion(system_prompt, user_prompt)
            except Exception as exc:
                if not is_transient_error(exc):
                    raise
                last_error = exc
                if attempt < self.settings.max_transport_retries:
                    delay = self.settings.retry_base_delay_seconds * (2**attempt)
                    self._logger.warning(
                        "LLM RETRY type=transport attempt=%s delay_seconds=%s",
                        attempt + 1,
                        delay,
                        extra={"attempt": attempt + 1, "delay_seconds": delay},
                    )
                    if delay:
                        time.sleep(delay)
        raise LLMServiceError() from last_error

    @staticmethod
    def _correction_note(fields: str) -> str:
        """A short, value-free instruction appended on a content retry."""

        return (
            "\n\nYOUR PREVIOUS RESPONSE FAILED STRUCTURE VALIDATION on: "
            + fields
            + ". Return ONLY a JSON object that matches the schema exactly. "
            "Numeric fields must be plain JSON numbers with no units or text "
            '(for example 1900, not "1900 kcal"); use null for values you cannot '
            "estimate; nested fields must be JSON objects with the required keys. "
            "No markdown fences, no commentary, no extra top-level fields."
        )

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[BaseModel],
    ) -> BaseModel:
        """Call Groq, parse JSON and validate against ``response_schema``.

        Malformed JSON or schema-mismatched fields are retried a bounded number
        of times with stricter instructions. Transport errors are retried
        separately inside ``_request_with_transport_retries``.
        """

        if self._client is None and not self.settings.is_llm_configured:
            raise ConfigurationError()

        extra_note = ""
        last_content_error: StructuredOutputError | None = None
        last_validation: ValidationError | None = None

        for attempt in range(self.settings.max_content_retries + 1):
            try:
                content = self._request_with_transport_retries(
                    system_prompt, user_prompt + extra_note
                )
                payload = parse_json_response(content)
                return response_schema.model_validate(payload)
            except StructuredOutputError as exc:
                # No raw content or values are logged or echoed back.
                last_content_error = exc
                fields = "the root JSON object (invalid or non-JSON response)"
            except ValidationError as exc:
                last_validation = exc
                items = exc.errors()[:5]
                fields = ", ".join(
                    ".".join(str(part) for part in item.get("loc", ("?",)))
                    for item in items
                )
                last_content_error = StructuredOutputError(
                    f"response did not match the required structure ({fields})"
                )

            if attempt >= self.settings.max_content_retries:
                assert last_content_error is not None
                if last_validation is not None:
                    raise last_content_error from last_validation
                raise last_content_error

            self._logger.warning(
                "LLM RETRY type=content attempt=%s fields=%s",
                attempt + 1,
                fields,
                extra={"attempt": attempt + 1, "fields": fields},
            )
            extra_note = self._correction_note(fields)

        assert last_content_error is not None
        raise last_content_error
