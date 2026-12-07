"""Streamlit entry point for the MAS Fitness & Diet Planner.

Run locally with:  streamlit run mas_fitness_diet/app.py
"""

from __future__ import annotations

import os
import sys

# Make imports work whether Streamlit starts from the repo root or this folder.
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import streamlit as st

from application.controller import generate_user_report
from config.settings import get_settings
from schemas.user_profile import (
    ActivityLevel,
    Budget,
    CuisinePreference,
    ExperienceLevel,
    FitnessGoal,
    FoodPreference,
    Gender,
    WorkoutDuration,
    WorkoutPreference,
)


def _pretty(value: str) -> str:
    return value.replace("_", " ").title()


def _options(enum) -> list[str]:
    return [item.value for item in enum]


def _split_list(text: str) -> list[str]:
    return [item.strip() for item in (text or "").split(",") if item.strip()]


st.set_page_config(
    page_title="MAS Fitness & Diet Planner",
    page_icon="🏋️",
    layout="centered",
)

st.title("MAS Fitness & Diet Planner")
st.caption(
    "Personalized fitness and nutrition ideas in a downloadable PDF. "
    "For adults aged 18 and above."
)

with st.sidebar:
    st.header("How it works")
    st.markdown(
        "1. Fill in your profile.\n"
        "2. We validate it and check safety rules.\n"
        "3. Specialized agents draft nutrition and workout ideas.\n"
        "4. The validated result is rendered as a PDF.\n"
    )
    st.info(
        "Your details are used for this request only. Nothing is stored, and no "
        "account is required. This report is informational, not medical advice."
    )

settings = get_settings()
if not settings.is_llm_configured:
    st.warning(
        "AI service is not configured yet. Set `GROQ_API_KEY` in your local `.env` "
        "file or in Streamlit Cloud secrets, then restart the app.",
        icon="⚙️",
    )

with st.form("profile_form"):
    st.subheader("Personal information")
    col1, col2 = st.columns(2)
    full_name = col1.text_input("Full name*", max_chars=200)
    age = col2.number_input("Age*", min_value=0, max_value=120, value=25)
    gender = col1.selectbox("Gender*", _options(Gender), format_func=_pretty)
    location = col2.text_input("Location*", max_chars=200)
    height_cm = col1.number_input(
        "Height (cm)*", min_value=0.0, max_value=250.0, value=170.0, step=0.5
    )
    weight_kg = col2.number_input(
        "Current weight (kg)*", min_value=0.0, max_value=400.0, value=70.0, step=0.5
    )

    st.subheader("Health information")
    st.caption("Optional. Use commas to separate multiple entries.")
    medical_conditions = st.text_input("Medical conditions")
    allergies = st.text_input("Allergies (food or other)")
    medications = st.text_input("Current medications")
    physical_limitations = st.text_input("Physical limitations or injuries")
    dietary_restrictions = st.text_input("Dietary restrictions")

    st.subheader("Fitness preferences")
    col1, col2 = st.columns(2)
    fitness_goal = col1.selectbox(
        "Fitness goal*", _options(FitnessGoal), format_func=_pretty
    )
    target_weight = col2.number_input(
        "Target weight (kg, optional)", min_value=0.0, max_value=400.0, value=0.0, step=0.5
    )
    activity_level = col1.selectbox(
        "Activity level*", _options(ActivityLevel), format_func=_pretty
    )
    workout_preference = col2.selectbox(
        "Workout preference*", _options(WorkoutPreference), format_func=_pretty
    )
    experience_level = col1.selectbox(
        "Experience level*", _options(ExperienceLevel), format_func=_pretty
    )
    workout_duration = col2.selectbox(
        "Workout duration*", _options(WorkoutDuration), format_func=_pretty
    )
    workout_days = st.slider("Available workout days per week*", 1, 7, 4)

    st.subheader("Dietary preferences")
    col1, col2 = st.columns(2)
    food_preference = col1.selectbox(
        "Food preference*", _options(FoodPreference), format_func=_pretty
    )
    cuisine_preference = col2.selectbox(
        "Cuisine preference*", _options(CuisinePreference), format_func=_pretty
    )
    meals_per_day = col1.slider("Meals per day*", 3, 6, 4)
    budget = col2.selectbox("Budget*", _options(Budget), format_func=_pretty)
    foods_to_avoid = st.text_input("Foods to avoid")

    submitted = st.form_submit_button("Generate my plan", type="primary", use_container_width=True)

if submitted:
    profile_data = {
        "full_name": full_name,
        "age": int(age),
        "gender": gender,
        "location": location,
        "height_cm": float(height_cm),
        "weight_kg": float(weight_kg),
        "medical_conditions": _split_list(medical_conditions),
        "allergies": _split_list(allergies),
        "medications": medications,
        "physical_limitations": _split_list(physical_limitations),
        "dietary_restrictions": _split_list(dietary_restrictions),
        "fitness_goal": fitness_goal,
        "target_weight_kg": float(target_weight) if target_weight > 0 else None,
        "activity_level": activity_level,
        "workout_preference": workout_preference,
        "experience_level": experience_level,
        "workout_days": int(workout_days),
        "workout_duration": workout_duration,
        "food_preference": food_preference,
        "cuisine_preference": cuisine_preference,
        "meals_per_day": int(meals_per_day),
        "budget": budget,
        "foods_to_avoid": _split_list(foods_to_avoid),
    }

    step_labels = {
        "calculations": "Calculating metrics",
        "profile_analysis": "Analyzing your profile",
        "safety_assessment": "Checking safety rules",
        "nutrition_agent": "Building your meal plan",
        "fitness_agent": "Building your workout plan",
        "aggregator": "Combining your plan",
        "validation": "Validating your plan",
        "correction": "Improving your plan",
        "pdf_generator": "Rendering your PDF",
    }
    progress = st.progress(0, text="Preparing…")
    completed_steps: list[str] = []

    def on_step(node: str) -> None:
        completed_steps.append(node)
        percent = min(95, 10 + int(85 * len(completed_steps) / len(step_labels)))
        progress.progress(percent, text=step_labels.get(node, node) + "…")

    try:
        response = generate_user_report(profile_data, on_step=on_step)
    except TypeError as exc:
        if "on_step" not in str(exc):
            raise
        # A stale cached controller (older deployment) has no progress support.
        response = generate_user_report(profile_data)
    finally:
        progress.empty()

    if response.success and response.pdf_bytes:
        st.success(response.message)
        if response.summary:
            st.info(response.summary)
        file_name = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in full_name
        ).strip("_") or "User"
        st.download_button(
            "⬇️ Download your PDF plan",
            data=response.pdf_bytes,
            file_name=f"MAS_Plan_{file_name}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
        st.caption("Reference ID: " + (response.request_id or "unavailable"))
    else:
        st.error(response.message)
        if response.error_code:
            st.caption("Error code: " + response.error_code)

st.divider()
st.caption(
    "This tool provides general information only. It does not diagnose, treat, or "
    "prescribe, and it does not verify medical suitability. Consult a qualified "
    "professional before starting a new diet or exercise programme."
)
