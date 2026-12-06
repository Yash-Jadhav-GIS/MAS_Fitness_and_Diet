"""Runtime configuration loaded from environment variables / Streamlit secrets.

No API key is stored in source control. The repository ``.env`` is kept empty;
users supply their own key locally or through Streamlit Cloud secrets.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

from config import constants

load_dotenv()


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _streamlit_secret(name: str) -> str | None:
    """Read a Streamlit Cloud secret when running inside Streamlit.

    The import is guarded so that core modules and tests do not require the
    Streamlit package at import time.
    """

    try:
        import streamlit as st  # type: ignore

        secrets = getattr(st, "secrets", None)
        if secrets is not None and name in secrets:
            value = secrets[name]
            return str(value) if value is not None else None
    except Exception:  # pragma: no cover - depends on the host process
        return None
    return None


def _value(name: str, default: str = "") -> str:
    secret = _streamlit_secret(name)
    if secret:
        return secret
    return os.getenv(name, default) or default


@dataclass(frozen=True)
class Settings:
    """Immutable snapshot of the configuration used by one request."""

    groq_api_key: str = ""
    groq_model: str = constants.DEFAULT_GROQ_MODEL
    max_correction_attempts: int = constants.MAX_CORRECTION_ATTEMPTS
    max_content_retries: int = constants.MAX_CONTENT_RETRIES
    max_transport_retries: int = constants.MAX_TRANSPORT_RETRIES
    request_timeout_seconds: float = constants.REQUEST_TIMEOUT_SECONDS
    retry_base_delay_seconds: float = constants.RETRY_BASE_DELAY_SECONDS
    temperature: float = constants.DEFAULT_TEMPERATURE
    max_completion_tokens: int = constants.MAX_COMPLETION_TOKENS
    log_level: str = "INFO"

    @property
    def is_llm_configured(self) -> bool:
        return bool(self.groq_api_key.strip())

    def require_api_key(self) -> str:
        """Return the key or raise if it has not been configured."""

        if not self.is_llm_configured:
            raise ValueError("GROQ_API_KEY is not configured")
        return self.groq_api_key


def load_settings() -> Settings:
    """Build a fresh ``Settings`` from the current environment/secrets."""

    return Settings(
        groq_api_key=_value("GROQ_API_KEY", "").strip(),
        groq_model=_value("GROQ_MODEL", constants.DEFAULT_GROQ_MODEL).strip(),
        max_correction_attempts=max(
            0, _get_int("MAX_CORRECTION_ATTEMPTS", constants.MAX_CORRECTION_ATTEMPTS)
        ),
        max_content_retries=max(
            0, _get_int("MAX_CONTENT_RETRIES", constants.MAX_CONTENT_RETRIES)
        ),
        max_transport_retries=max(
            0, _get_int("MAX_TRANSPORT_RETRIES", constants.MAX_TRANSPORT_RETRIES)
        ),
        request_timeout_seconds=max(
            1.0,
            _get_float("REQUEST_TIMEOUT_SECONDS", constants.REQUEST_TIMEOUT_SECONDS),
        ),
        retry_base_delay_seconds=max(
            0.0,
            _get_float("RETRY_BASE_DELAY_SECONDS", constants.RETRY_BASE_DELAY_SECONDS),
        ),
        temperature=max(
            0.0, _get_float("TEMPERATURE", constants.DEFAULT_TEMPERATURE)
        ),
        max_completion_tokens=max(
            256, _get_int("MAX_COMPLETION_TOKENS", constants.MAX_COMPLETION_TOKENS)
        ),
        log_level=_value("LOG_LEVEL", "INFO").upper() or "INFO",
    )


# Backwards-friendly module-level snapshot; callers that need live secrets
# (Streamlit Cloud) should use ``get_settings()``.
settings = load_settings()


def get_settings() -> Settings:
    return load_settings()
