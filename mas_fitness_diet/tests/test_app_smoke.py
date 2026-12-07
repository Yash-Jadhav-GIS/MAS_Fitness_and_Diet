"""Streamlit UI smoke test — the page must render without a configured key."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_app_renders_without_secrets():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    assert at.title[0].value == "MAS Fitness & Diet Planner"
    assert len(at.form) == 1

    # Submitting the form must complete without an uncaught UI exception.
    # With no key configured, the app shows a friendly setup error.
    if at.button:
        at.button[0].click()
        at.run()
    assert not at.exception, at.exception
