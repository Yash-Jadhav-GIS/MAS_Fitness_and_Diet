"""Domain constants and deterministic rule inputs."""

from __future__ import annotations

MIN_AGE = 18
MAX_AGE = 120

MIN_HEIGHT_CM = 50.0
MAX_HEIGHT_CM = 250.0
MIN_WEIGHT_KG = 20.0
MAX_WEIGHT_KG = 400.0

MIN_WORKOUT_DAYS = 3
MAX_WORKOUT_DAYS = 7
MIN_MEALS_PER_DAY = 3
MAX_MEALS_PER_DAY = 6

NUMBER_OF_PLAN_DAYS = 7
NUMBER_OF_MEAL_OPTIONS = 10
MEAL_KCAL_SPLIT = {
    "breakfast": 25.0,
    "lunch": 30.0,
    "snacks": 15.0,
    "dinner": 30.0,
}

# Mifflin-St Jeor activity multipliers. These are estimates, not measurements.
ACTIVITY_FACTORS = {
    "sedentary": 1.20,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
}

WORKOUT_DURATION_MINUTES = {
    "30_min": 30,
    "45_min": 45,
    "60_min": 60,
    "90_min": 90,
}

# Adult BMI categories (with the recognized limitation that BMI does not
# distinguish muscle mass from fat mass).
BMI_CATEGORIES = (
    (18.5, "Underweight"),
    (25.0, "Normal range"),
    (30.0, "Overweight"),
    (float("inf"), "Obese range"),
)

# Groq Free Plan model (Llama 3.3 70B is Enterprise-only as of Aug 2026).
# Any currently supported model can be selected via GROQ_MODEL.
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
MAX_CORRECTION_ATTEMPTS = 2
MAX_CONTENT_RETRIES = 2
MAX_TRANSPORT_RETRIES = 4
MAX_COMPLETION_TOKENS = 4096
REQUEST_TIMEOUT_SECONDS = 60.0
RETRY_BASE_DELAY_SECONDS = 2.0
DEFAULT_TEMPERATURE = 0.2

DISCLAIMER = (
    "This report is informational and general in nature. It is not a medical "
    "diagnosis, prescription, treatment plan, or a guarantee of results. "
    "Estimates such as BMI, BMR, TDEE, calorie and nutrient values are "
    "approximate. Consult a qualified healthcare or fitness professional "
    "before starting a new diet or exercise programme, especially if you have "
    "a medical condition, are taking medication, or are pregnant."
)

GENERAL_NOTE = (
    "The plan was generated from the information you supplied. It does not "
    "verify identity or medical suitability, and it does not replace personal "
    "professional advice."
)
