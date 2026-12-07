"""In-memory PDF generation with ReportLab (HLD Part II, section 33).

Nothing is written to a persistent filesystem path; the returned BytesIO is
handed directly to Streamlit's download button.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from schemas.nutrition import DayMeals, Meal
from schemas.report import ReportData
from templates.report_styles import AVAILABLE_WIDTH, HEADER_BACKGROUND, build_styles
from utils.exceptions import ReportGenerationError


def _escape(value: Any) -> str:
    from xml.sax.saxutils import escape

    return escape("" if value is None else str(value))


def _paragraph(text: Any, style) -> Any:
    from reportlab.platypus import Paragraph

    return Paragraph(_escape(text).replace("\n", "<br/>"), style)


def _table(rows: list[list[Any]], widths: list[float], styles: dict) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(HEADER_BACKGROUND)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C4C8")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F6")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def _header_row(labels: list[str], styles: dict) -> list[Any]:
    return [_paragraph(label, styles["cell_header"]) for label in labels]


def _meal_cell(meal: Meal | None, styles: dict) -> Any:
    if meal is None:
        return _paragraph("—", styles["cell"])
    lines = [f"<b>{_escape(meal.name)}</b>", _escape(meal.portions), _escape(meal.description)]
    from reportlab.platypus import Paragraph

    return Paragraph("<br/>".join(lines), styles["cell"])


def _nutrition_section(report: ReportData, story: list[Any], styles: dict) -> None:
    from reportlab.platypus import Spacer

    story.append(_paragraph("2. Nutrition plan", styles["section"]))
    plan = report.nutrition
    if plan is None:
        story.append(
            _paragraph(
                "No nutrition plan was generated. See the safety notes below.",
                styles["body"],
            )
        )
        return

    story.append(_paragraph(plan.strategy, styles["body"]))
    targets = plan.daily_targets
    target_text = (
        f"Estimated daily targets — calories: {targets.calories or 'not estimated'}, "
        f"protein: {targets.protein_g if targets.protein_g is not None else 'not estimated'} g, "
        f"carbs: {targets.carbs_g if targets.carbs_g is not None else 'not estimated'} g, "
        f"fat: {targets.fat_g if targets.fat_g is not None else 'not estimated'} g."
    )
    story.append(_paragraph(target_text, styles["body"]))
    if targets.note:
        story.append(_paragraph(targets.note, styles["note"]))

    rows: list[list[Any]] = [_header_row(["Day", "Breakfast", "Lunch", "Snack", "Dinner"], styles)]
    day: DayMeals
    for day in plan.meals:
        rows.append(
            [
                _paragraph(day.day, styles["cell"]),
                _meal_cell(day.breakfast, styles),
                _meal_cell(day.lunch, styles),
                _meal_cell(day.snack, styles),
                _meal_cell(day.dinner, styles),
            ]
        )
    story.append(_table(rows, [28, 122, 122, 112, 139], styles))
    story.append(Spacer(1, 6))

    for title, items in (
        ("Nutrition notes", plan.recommendations),
        ("Nutrition safety notes", plan.safety_notes),
    ):
        if items:
            story.append(_paragraph(title, styles["section"]))
            for item in items:
                story.append(_paragraph(f"• {item}", styles["body"]))


def _fitness_section(report: ReportData, story: list[Any], styles: dict) -> None:
    from reportlab.platypus import Paragraph, Spacer

    story.append(_paragraph("3. Workout plan", styles["section"]))
    plan = report.fitness
    if plan is None:
        story.append(
            _paragraph(
                "No workout plan was generated. See the safety notes below.",
                styles["body"],
            )
        )
        return

    story.append(_paragraph(plan.strategy, styles["body"]))
    rows: list[list[Any]] = [
        _header_row(["Day", "Focus", "Exercises", "Recovery / activity"], styles)
    ]
    for entry in plan.weekly_schedule:
        if entry.exercises:
            exercise_lines = [
                f"{exercise.name} — {exercise.sets} sets x {exercise.reps} reps, "
                f"rest {exercise.rest_seconds}s"
                for exercise in entry.exercises
            ]
        else:
            exercise_lines = ["Rest day"]
        alternatives = ", ".join(entry.alternative_activities) or "—"
        rows.append(
            [
                _paragraph(entry.day, styles["cell"]),
                _paragraph(entry.focus, styles["cell"]),
                Paragraph("<br/>".join(_escape(line) for line in exercise_lines), styles["cell"]),
                _paragraph(alternatives, styles["cell"]),
            ]
        )
    story.append(_table(rows, [28, 92, 300, 103], styles))
    story.append(Spacer(1, 6))

    if plan.warmup:
        story.append(_paragraph("Warm-up", styles["section"]))
        for item in plan.warmup:
            story.append(_paragraph(f"• {item}", styles["body"]))
    if plan.cooldown:
        story.append(_paragraph("Cool-down", styles["section"]))
        for item in plan.cooldown:
            story.append(_paragraph(f"• {item}", styles["body"]))
    for title, items in (
        ("Training notes", plan.recommendations),
        ("Workout safety notes", plan.safety_notes),
    ):
        if items:
            story.append(_paragraph(title, styles["section"]))
            for item in items:
                story.append(_paragraph(f"• {item}", styles["body"]))


def generate_pdf(report: ReportData) -> BytesIO:
    """Render a report into an in-memory PDF buffer.

    Raises ``ReportGenerationError`` if rendering fails or the output is empty.
    """

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.platypus import PageBreak, SimpleDocTemplate, Spacer

        styles = build_styles()
        buffer = BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title="MAS Fitness & Diet Plan",
            author="MAS Fitness & Diet Planner",
        )

        story: list[Any] = []
        title = "MAS Fitness & Diet Plan"
        if report.is_partial:
            title += " (Partial plan)"
        story.append(_paragraph(title, styles["title"]))
        if report.is_partial:
            story.append(
                _paragraph(
                    "Some sections could not be generated safely for this profile. "
                    "This is not a complete plan.",
                    styles["note"],
                )
            )
        story.append(
            _paragraph(
                f"Generated {report.generated_at} · Request {report.request_id}",
                styles["subtitle"],
            )
        )

        story.append(_paragraph("1. Profile and assessment", styles["section"]))
        profile_rows = [
            _header_row(["Field", "Detail"], styles),
            [_paragraph("Name", styles["cell"]), _paragraph(report.full_name, styles["cell"])],
            [_paragraph("Goal", styles["cell"]), _paragraph(report.fitness_goal, styles["cell"])],
        ]
        metrics = report.metrics
        detail_rows = [
            (label, value) for label, value in report.profile_details.items()
        ] + [
            ("BMI", f"{metrics.get('bmi', 'not estimated')} ({metrics.get('bmi_category', '—')})"),
            ("Estimated BMR / TDEE", f"{metrics.get('bmr_kcal', '—')} / {metrics.get('tdee_kcal', '—')} kcal"),
            ("Activity factor", metrics.get("activity_factor", "—")),
            ("Weight difference", f"{metrics.get('weight_difference_kg', '—')} kg" if metrics.get("weight_difference_kg") is not None else "Not specified"),
            ("Goal label", metrics.get("goal_label", "—")),
            ("Profile summary", report.profile_summary),
            ("General recommendations", "; ".join(report.general_recommendations) or "—"),
            ("Safety notes", "; ".join(report.safety_notes) or "No specific restrictions reported."),
        ]
        for label, value in detail_rows:
            profile_rows.append(
                [_paragraph(label, styles["cell"]), _paragraph(value, styles["cell"])]
            )
        story.append(_table(profile_rows, [110, AVAILABLE_WIDTH - 110], styles))
        if metrics.get("notes"):
            story.append(Spacer(1, 4))
            for note in metrics["notes"]:
                story.append(_paragraph(f"• {note}", styles["note"]))

        story.append(PageBreak())
        _nutrition_section(report, story, styles)
        story.append(PageBreak())
        _fitness_section(report, story, styles)

        story.append(Spacer(1, 10))
        story.append(_paragraph("Disclaimer", styles["section"]))
        story.append(_paragraph(report.disclaimer, styles["note"]))

        document.build(story)
    except ReportGenerationError:
        raise
    except Exception as exc:
        raise ReportGenerationError() from exc

    pdf_bytes = buffer.getvalue()
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ReportGenerationError("PDF output was empty or unreadable")

    buffer.seek(0)
    return buffer
