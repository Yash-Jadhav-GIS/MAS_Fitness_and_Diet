"""Adapt validated report data into a PDF-specific, JSON-compatible plan."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from config.constants import MEAL_KCAL_SPLIT
from services.seasonal_foods import seasonal_terms

MEAL_LABELS = {
    "breakfast": "Breakfast",
    "lunch": "Lunch",
    "snacks": "Snacks",
    "dinner": "Dinner",
}
DEFAULT_OPTIONS = {
    "include_dashboard": True,
    "include_profile": True,
    "include_diet": True,
    "include_workout": True,
    "include_checkin": True,
    "include_seasonal": True,
    "workout_days": None,
    "plan_days": 7,
    "meal_slots": ["Breakfast", "Lunch", "Snacks", "Dinner"],
    "options_per_meal": 10,
    "checkin_weeks": 4,
    "rest_day_style": "show",
}


def normalize_options(supplied: dict[str, Any] | None) -> dict[str, Any]:
    options = {**DEFAULT_OPTIONS, **(supplied or {})}
    for key in (
        "include_dashboard",
        "include_profile",
        "include_diet",
        "include_workout",
        "include_checkin",
        "include_seasonal",
    ):
        options[key] = bool(options[key])
    for key, low, high in (
        ("plan_days", 1, 7),
        ("options_per_meal", 3, 10),
        ("checkin_weeks", 1, 12),
    ):
        value = options[key]
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
    if options["workout_days"] is not None:
        value = options["workout_days"]
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 7:
            raise ValueError("workout_days must be between 1 and 7")
    if options["rest_day_style"] not in ("show", "hide"):
        raise ValueError("rest_day_style must be 'show' or 'hide'")

    slots = options["meal_slots"]
    if not isinstance(slots, list):
        raise ValueError("meal_slots must be a list")
    normalized = {label.casefold(): label for label in MEAL_LABELS.values()}
    selected = []
    for slot in slots:
        label = normalized.get(str(slot).casefold())
        if label is None:
            raise ValueError(f"unsupported meal slot: {slot}")
        if label not in selected:
            selected.append(label)
    options["meal_slots"] = selected
    return options


def _value(value: Any) -> Any:
    return getattr(value, "value", value)


def _seasonal_foods(region: str, season: str) -> tuple[list[str], list[str]]:
    fruits = {"apple", "banana", "guava", "lychee", "mango", "orange", "papaya",
              "pomegranate", "strawberry", "watermelon"}
    vegetables: list[str] = []
    fruit_list: list[str] = []
    for item in seasonal_terms(region, season):
        if item.casefold() in fruits:
            fruit_list.append(item.title())
        else:
            vegetables.append(item.title())
    return fruit_list, vegetables


def _macros(
    target_kcal: float | None,
    target_weight_kg: float | None,
    current_weight_kg: float | None,
    supplied: dict[str, Any],
) -> dict[str, float | None]:
    protein = supplied.get("protein_g")
    carbs = supplied.get("carbs_g")
    fat = supplied.get("fat_g")
    if target_kcal is None or target_kcal <= 0:
        return {"protein_g": protein, "carbs_g": carbs, "fat_g": fat}

    complete = all(isinstance(v, (int, float)) and v >= 0 for v in (protein, carbs, fat))
    if complete:
        total = protein * 4 + carbs * 4 + fat * 9
        if abs(total - target_kcal) <= target_kcal * 0.03:
            return {
                "protein_g": round(protein, 1),
                "carbs_g": round(carbs, 1),
                "fat_g": round(fat, 1),
            }

    reference_weight = target_weight_kg or current_weight_kg
    if not reference_weight or reference_weight <= 0:
        return {"protein_g": protein, "carbs_g": carbs, "fat_g": fat}
    protein = 1.8 * reference_weight
    fat = target_kcal * 0.275 / 9
    carbs = (target_kcal - protein * 4 - fat * 9) / 4
    if carbs < 0:
        protein = min(1.6 * reference_weight, target_kcal * 0.25 / 4)
        fat = target_kcal * 0.25 / 9
        carbs = max(0, (target_kcal - protein * 4 - fat * 9) / 4)
    return {
        "protein_g": round(protein, 1),
        "carbs_g": round(carbs, 1),
        "fat_g": round(fat, 1),
    }


def build_plan(
    report: Any,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create PDF input from a ReportData model or its JSON-compatible mapping."""

    data = report.model_dump(mode="json") if hasattr(report, "model_dump") else dict(report)
    options = normalize_options(options)
    profile = data.get("profile") or {}
    metrics = data.get("metrics") or {}
    nutrition = data.get("nutrition") or {}
    fitness = data.get("fitness") or {}
    daily = nutrition.get("daily_targets") or {}
    meal_tables = nutrition.get("tables") or []
    schedule = fitness.get("weekly_schedule") or []

    table_by_slot = {
        MEAL_LABELS.get(str(table.get("meal", "")).casefold(), ""): table
        for table in meal_tables
    }
    selected_slots = [
        slot for slot in options["meal_slots"] if slot in table_by_slot
    ]

    target_kcal = metrics.get("calorie_target_kcal") or daily.get("calories")
    tdee = metrics.get("tdee_kcal")
    adjustment = metrics.get("calorie_adjustment_kcal")
    if adjustment is None and target_kcal is not None and tdee is not None:
        adjustment = target_kcal - tdee
    meal_split: dict[str, float] = {}
    raw_shares = {
        slot: float(table_by_slot[slot].get("kcal_share_pct", MEAL_KCAL_SPLIT[slot.casefold()]))
        for slot in selected_slots
    }
    share_total = sum(raw_shares.values())
    if share_total:
        meal_split = {slot: share / share_total for slot, share in raw_shares.items()}

    meals: dict[str, list[dict[str, Any]]] = {}
    for slot in selected_slots:
        table = table_by_slot[slot]
        choices = table.get("options") or []
        meals[slot] = [
            {
                "name": option.get("option", ""),
                "items": option.get("food_items", ""),
                "kcal": option.get("total_kcal"),
            }
            for option in choices[: options["options_per_meal"]]
        ]

    generated_at = str(data.get("generated_at") or "")
    try:
        generated_date = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        date_label = f"{generated_date.day} {generated_date.strftime('%b %Y')}"
    except (ValueError, TypeError):
        try:
            generated_date = datetime.strptime(generated_at, "%Y-%m-%d %H:%M")
            date_label = f"{generated_date.day} {generated_date.strftime('%b %Y')}"
        except (ValueError, TypeError):
            date_label = generated_at

    # Keep one row per calendar day; meal selections rotate deterministically.
    weekly_schedule: list[dict[str, Any]] = []
    day_names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    for index, entry in enumerate(
        sorted(schedule, key=lambda row: row.get("day", 0))[: options["plan_days"]]
    ):
        if options["rest_day_style"] == "hide" and entry.get("is_rest_day"):
            continue
        exercise_names = [exercise.get("name", "") for exercise in entry.get("exercises", [])]
        workout = "Rest" if entry.get("is_rest_day") else entry.get("focus", "")
        row: dict[str, Any] = {
            "day": day_names[entry.get("day", index + 1) - 1]
            if 1 <= entry.get("day", index + 1) <= 7
            else f"Day {index + 1}",
            "workout": workout,
        }
        if exercise_names and not entry.get("is_rest_day"):
            row["workout"] += ": " + ", ".join(exercise_names)
        for slot in selected_slots:
            choices = meals.get(slot, [])
            row[slot] = choices[index % len(choices)]["name"] if choices else "—"
        weekly_schedule.append(row)

    training_days = [entry for entry in schedule if not entry.get("is_rest_day")]
    requested_workout_days = options["workout_days"]
    if requested_workout_days is None:
        requested_workout_days = max(1, len(training_days))
    if (
        options["include_workout"]
        and requested_workout_days > len(training_days)
        and training_days
    ):
        raise ValueError("workout_days exceeds the number of generated training days")
    workouts = []
    for index, entry in enumerate(training_days[:requested_workout_days], start=1):
        exercises = []
        for exercise in entry.get("exercises", []):
            unit = exercise.get("unit", "reps")
            reps = exercise.get("rep_range")
            if unit in ("seconds", "duration"):
                seconds = exercise.get("duration_seconds")
                reps = f"{seconds} sec" if seconds is not None else ""
                if exercise.get("intensity"):
                    reps = f"{reps} · {exercise['intensity']}".strip(" ·")
            elif unit == "bodyweight" and not reps:
                reps = "Bodyweight"
            exercises.append(
                {
                    "name": exercise.get("name", ""),
                    "sets": exercise.get("sets"),
                    "reps": reps,
                    "weight": exercise.get("weight_range"),
                }
            )
        workouts.append(
            {
                "title": entry.get("focus") or f"Training Day {index}",
                "exercises": exercises,
            }
        )

    region = metrics.get("region") or (profile.get("city") or {}).get("country", "IN")
    season = metrics.get("season") or ""
    fruits, vegetables = _seasonal_foods(region, season)
    measurements = profile.get("body_measurements") or {}
    waist = measurements.get("waist_cm") or measurements.get("belly_cm")
    hip = measurements.get("hip_cm")
    gender = _value(profile.get("gender", ""))
    ratio = round(waist / hip, 2) if waist and hip else None
    ratio_limit = 0.9 if gender == "male" else 0.85 if gender == "female" else None

    target_weight = profile.get("target_weight_kg")
    current_weight = profile.get("weight_kg")
    macro_values = _macros(
        target_kcal,
        target_weight,
        current_weight,
        daily,
    )
    goal = _value(data.get("fitness_goal", ""))
    options["workout_days"] = min(requested_workout_days, 7)
    options["plan_days"] = min(options["plan_days"], 7)

    return {
        "request_id": data.get("request_id", ""),
        "name": data.get("full_name", ""),
        "city": (profile.get("city") or {}).get("name") or profile.get("location", ""),
        "season": season,
        "date": date_label,
        "goal": str(goal).replace("_", " ").title(),
        "profile": {
            "age": profile.get("age"),
            "gender": str(gender).title(),
            "height_cm": profile.get("height_cm"),
            "weight_kg": current_weight,
            "target_weight_kg": target_weight,
            "diet_type": str(_value(profile.get("food_preference", "")))
            .replace("_", " ")
            .title(),
            "training": ", ".join(
                str(_value(activity)).replace("_", " ").title()
                for activity in profile.get("activity_types", [])
            ) or str(_value(profile.get("workout_preference", ""))).title(),
            "experience": str(_value(profile.get("experience_level", ""))).title(),
        },
        "measurements": {
            "waist": waist,
            "belly": measurements.get("belly_cm"),
            "hip": hip,
            "chest": measurements.get("chest_cm"),
            "body_fat_pct": metrics.get("body_fat_pct"),
            "waist_hip_ratio": ratio,
            "waist_hip_elevated": (
                ratio is not None and ratio_limit is not None and ratio > ratio_limit
            ),
        },
        "calories": {
            "bmi": metrics.get("bmi"),
            "tdee": tdee,
            "target": target_kcal,
            "deficit": adjustment,
            **macro_values,
            "meal_split": meal_split,
        },
        "meals": meals,
        "weekly_schedule": weekly_schedule,
        "workouts": workouts,
        "seasonal": {
            "fruits": fruits,
            "vegetables": vegetables,
            "nutrients": "",
        },
        "tips": list(nutrition.get("recommendations", []))
        + list(fitness.get("recommendations", [])),
        "safety": list(
            dict.fromkeys(
                list(data.get("safety_notes", []))
                + list(nutrition.get("safety_notes", []))
                + list(fitness.get("safety_notes", []))
            )
        ),
        "options": options,
    }
