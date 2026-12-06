"""Structured, privacy-safe operational logging.

Log messages must never contain profile data, prompts, model responses or
secrets. Callers log event names and non-sensitive counters only.
"""

from __future__ import annotations

import logging
from typing import Optional

from config.settings import get_settings

LOGGER_NAME = "mas_fitness"
_configured = False


def configure_logging(level: Optional[str] = None) -> logging.Logger:
    """Configure the application logger once and return it."""

    global _configured
    logger = logging.getLogger(LOGGER_NAME)

    if not _configured:
        log_level = (level or get_settings().log_level or "INFO").upper()
        numeric_level = getattr(logging, log_level, logging.INFO)
        logger.setLevel(numeric_level)

        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
            )
        )
        logger.addHandler(handler)
        logger.propagate = False
        _configured = True

    return logger


def get_logger(component: Optional[str] = None) -> logging.Logger:
    """Return a child logger, e.g. ``mas_fitness.graph.nodes``."""

    configure_logging()
    if component:
        return logging.getLogger(f"{LOGGER_NAME}.{component}")
    return logging.getLogger(LOGGER_NAME)
