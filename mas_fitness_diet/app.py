"""Streamlit entry point for the MAS Fitness & Diet Planner.

Run locally with:  streamlit run mas_fitness_diet/app.py
"""

from __future__ import annotations

import os
import sys
import json
from datetime import date

# Make imports work whether Streamlit starts from the repo root or this folder.
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import streamlit as st

from application.controller import generate_user_report
from config.settings import get_settings
from pdf_report import build_plan_pdf, pdf_page_count
from plan_builder import build_plan
from schemas.user_profile import (
    ActivityLevel,
    ActivityType,
    Budget,
    CuisinePreference,
    ExperienceLevel,
    FitnessGoal,
    FoodPreference,
    Gender,
    GoalMode,
    WorkoutDuration,
    WorkoutPreference,
)
from services.seasonal_foods import INDIAN_CITIES


def _pretty(value: str) -> str:
    return value.replace("_", " ").title()


def _options(enum) -> list[str]:
    return [item.value for item in enum]


def _split_list(text: str) -> list[str]:
    return [item.strip() for item in (text or "").split(",") if item.strip()]


@st.cache_data(show_spinner=False)
def _cached_pdf(plan_json: str) -> bytes:
    return build_plan_pdf(json.loads(plan_json))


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
    today = date.today()
    date_of_birth = col2.date_input(
        "Date of birth*",
        value=date(today.year - 30, today.month, today.day),
        min_value=date(1900, 1, 1),
        max_value=today,
    )
    gender = col1.selectbox("Gender*", _options(Gender), format_func=_pretty)
    city_names = [str(city["name"]) for city in INDIAN_CITIES]
    city_name = col2.selectbox("City*", city_names)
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
    goal_mode = col1.radio(
        "Goal selection*",
        _options(GoalMode),
        format_func=_pretty,
        horizontal=True,
    )
    fitness_goal = None
    if goal_mode == "manual":
        fitness_goal = col2.selectbox(
            "Fitness goal*",
            _options(FitnessGoal),
            format_func=_pretty,
        )
    else:
        col2.caption("AI will select the general goal from the supplied profile.")
    target_weight = col2.number_input(
        "Target weight (kg, optional)", min_value=0.0, max_value=400.0, value=0.0, step=0.5
    )
    activity_level = col1.selectbox(
        "Activity level*", _options(ActivityLevel), format_func=_pretty
    )
    workout_preference = col2.selectbox(
        "Workout preference*", _options(WorkoutPreference), format_func=_pretty
    )
    activity_types = st.multiselect(
        "Activity types*",
        _options(ActivityType),
        default=["gym"],
        format_func=_pretty,
    )
    experience_level = col1.selectbox(
        "Experience level*", _options(ExperienceLevel), format_func=_pretty
    )
    workout_duration = col2.selectbox(
        "Workout duration*", _options(WorkoutDuration), format_func=_pretty
    )
    workout_days = st.slider("Available workout days per week*", 3, 7, 4)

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

    with st.expander("Advanced options"):
        st.caption("Optional body measurements and a recent weight check-in.")
        measure_col1, measure_col2 = st.columns(2)
        chest_cm = measure_col1.number_input("Chest (cm)", min_value=0.0, max_value=300.0, value=0.0, step=0.5)
        waist_cm = measure_col2.number_input("Waist (cm)", min_value=0.0, max_value=300.0, value=0.0, step=0.5)
        belly_cm = measure_col1.number_input("Belly (cm)", min_value=0.0, max_value=300.0, value=0.0, step=0.5)
        thigh_cm = measure_col2.number_input("Thigh (cm)", min_value=0.0, max_value=300.0, value=0.0, step=0.5)
        neck_cm = measure_col1.number_input("Neck (cm)", min_value=0.0, max_value=300.0, value=0.0, step=0.5)
        hip_cm = measure_col2.number_input("Hip (cm)", min_value=0.0, max_value=300.0, value=0.0, step=0.5)
        reported_weight = st.number_input(
            "Latest reported weight (kg, optional)",
            min_value=0.0,
            max_value=400.0,
            value=0.0,
            step=0.5,
        )

    submitted = st.form_submit_button("Generate my plan", type="primary", use_container_width=True)

if submitted:
    st.session_state.pop("weekly_plan_report", None)
    st.session_state.pop("weekly_plan_pdf", None)
    st.session_state.pop("weekly_plan_pdf_key", None)
    derived_age = today.year - date_of_birth.year - (
        (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
    )
    city = next(city for city in INDIAN_CITIES if str(city["name"]) == city_name)
    body_measurements = {
        "chest_cm": chest_cm if chest_cm > 0 else None,
        "waist_cm": waist_cm if waist_cm > 0 else None,
        "belly_cm": belly_cm if belly_cm > 0 else None,
        "thigh_cm": thigh_cm if thigh_cm > 0 else None,
        "neck_cm": neck_cm if neck_cm > 0 else None,
        "hip_cm": hip_cm if hip_cm > 0 else None,
    }
    if not any(value is not None for value in body_measurements.values()):
        body_measurements = None

    profile_data = {
        "full_name": full_name,
        "age": int(derived_age),
        "date_of_birth": date_of_birth.isoformat(),
        "gender": gender,
        "location": city_name,
        "city": city,
        "height_cm": float(height_cm),
        "weight_kg": float(weight_kg),
        "medical_conditions": _split_list(medical_conditions),
        "allergies": _split_list(allergies),
        "medications": medications,
        "physical_limitations": _split_list(physical_limitations),
        "dietary_restrictions": _split_list(dietary_restrictions),
        "body_measurements": body_measurements,
        "goal_mode": goal_mode,
        "fitness_goal": fitness_goal if goal_mode == "manual" else None,
        "target_weight_kg": float(target_weight) if target_weight > 0 else None,
        "activity_level": activity_level,
        "workout_preference": workout_preference,
        "activity_types": activity_types,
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
        response = generate_user_report(
            profile_data,
            on_step=on_step,
            reported_weight_kg=float(reported_weight) if reported_weight > 0 else None,
        )
    except TypeError as exc:
        if "on_step" not in str(exc):
            raise
        # A stale cached controller (older deployment) has no progress support.
        response = generate_user_report(
            profile_data,
            reported_weight_kg=float(reported_weight) if reported_weight > 0 else None,
        )
    finally:
        progress.empty()

    if response.success and response.pdf_bytes:
        st.success(response.message)
        if response.summary:
            st.info(response.summary)
        if response.report_data:
            st.session_state["weekly_plan_report"] = response.report_data
            st.session_state["weekly_plan_name"] = full_name
        else:
            fallback_name = "".join(
                ch if ch.isalnum() or ch in ("-", "_") else "_"
                for ch in full_name
            ).strip("_") or "User"
            st.download_button(
                "⬇️ Download your PDF plan",
                data=response.pdf_bytes,
                file_name=f"{fallback_name}_weekly_plan.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        st.caption("Reference ID: " + (response.request_id or "unavailable"))
    else:
        st.error(response.message)
        if response.error_code:
            st.caption("Error code: " + response.error_code)

if st.session_state.get("weekly_plan_report"):
    report_data = st.session_state["weekly_plan_report"]
    source_plan = build_plan(report_data)
    available_training_days = sum(
        1
        for day in report_data.get("fitness", {}).get("weekly_schedule", [])
        if not day.get("is_rest_day")
    )
    max_selectable_workouts = max(1, min(7, available_training_days))
    available_slots = list(source_plan.get("meals", {}))

    with st.expander("Customise your PDF", expanded=True):
        option_col1, option_col2 = st.columns(2)
        include_dashboard = option_col1.checkbox("Include dashboard", value=True)
        include_profile = option_col2.checkbox("Include profile", value=True)
        include_diet = option_col1.checkbox("Include diet", value=True)
        include_workout = option_col2.checkbox("Include workout", value=True)
        include_checkin = option_col1.checkbox("Include check-in", value=True)
        include_seasonal = option_col2.checkbox("Include seasonal foods", value=True)
        workout_days_option = st.slider(
            "Workout days in PDF",
            min_value=1,
            max_value=max_selectable_workouts,
            value=max_selectable_workouts,
            disabled=max_selectable_workouts == 1,
        )
        meal_slots_option = st.multiselect(
            "Meal slots",
            options=available_slots,
            default=available_slots,
        )
        options_per_meal = st.slider(
            "Options per meal",
            min_value=3,
            max_value=10,
            value=10,
        )
        plan_days = st.slider("Days in weekly table", min_value=1, max_value=7, value=7)
        checkin_weeks = st.slider("Check-in weeks", min_value=1, max_value=12, value=4)
        rest_day_style = st.radio(
            "Rest days",
            options=["show", "hide"],
            format_func=_pretty,
            horizontal=True,
        )

    pdf_options = {
        "include_dashboard": include_dashboard,
        "include_profile": include_profile,
        "include_diet": include_diet,
        "include_workout": include_workout,
        "include_checkin": include_checkin,
        "include_seasonal": include_seasonal,
        "workout_days": workout_days_option,
        "plan_days": plan_days,
        "meal_slots": meal_slots_option,
        "options_per_meal": options_per_meal,
        "checkin_weeks": checkin_weeks,
        "rest_day_style": rest_day_style,
    }

    pdf_plan = build_plan(report_data, pdf_options)
    plan_json = json.dumps(pdf_plan, ensure_ascii=False, sort_keys=True)
    estimated_bytes = _cached_pdf(plan_json)
    st.caption(f"Estimated length: ~{pdf_page_count(estimated_bytes)} pages")
    if st.session_state.get("weekly_plan_pdf_key") != plan_json:
        st.session_state.pop("weekly_plan_pdf", None)
    if st.button("Generate PDF", type="primary", use_container_width=True):
        with st.spinner("Building your customised PDF…"):
            st.session_state["weekly_plan_pdf"] = _cached_pdf(plan_json)
            st.session_state["weekly_plan_pdf_key"] = plan_json
    if (
        st.session_state.get("weekly_plan_pdf")
        and st.session_state.get("weekly_plan_pdf_key") == plan_json
    ):
        safe_name = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_"
            for ch in st.session_state.get("weekly_plan_name", "User")
        ).strip("_") or "User"
        st.download_button(
            "⬇️ Download weekly plan",
            data=st.session_state["weekly_plan_pdf"],
            file_name=f"{safe_name}_weekly_plan.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

st.divider()
st.caption(
    "This tool provides general information only. It does not diagnose, treat, or "
    "prescribe, and it does not verify medical suitability. Consult a qualified "
    "professional before starting a new diet or exercise programme."
)
