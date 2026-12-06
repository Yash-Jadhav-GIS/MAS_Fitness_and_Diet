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

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[BaseModel],
    ) -> BaseModel:
        """Call Groq, parse JSON and validate against ``response_schema``."""

        if self._client is None and not self.settings.is_llm_configured:
            raise ConfigurationError()

        last_error: Exception | None = None
        for attempt in range(self.settings.max_transport_retries + 1):
            try:
                content = self._request_completion(system_prompt, user_prompt)
                payload = parse_json_response(content)
                return response_schema.model_validate(payload)
            except StructuredOutputError:
                # Content problems belong to the bounded correction loop.
                raise
            except ValidationError as exc:
                fields = ", ".join(
                    str(item.get("loc", ("?",))[0]) for item in exc.errors()[:5]
                )
                raise StructuredOutputError(
                    f"response did not match the required structure ({fields})"
                ) from exc
            except Exception as exc:
                if not is_transient_error(exc):
                    raise LLMServiceError() from exc
                last_error = exc
                if attempt < self.settings.max_transport_retries:
                    delay = self.settings.retry_base_delay_seconds * (2**attempt)
                    self._logger.warning(
                        "llm_transient_retry",
                        extra={"attempt": attempt + 1, "delay_seconds": delay},
                    )
                    if delay:
                        time.sleep(delay)

        raise LLMServiceError() from last_error
