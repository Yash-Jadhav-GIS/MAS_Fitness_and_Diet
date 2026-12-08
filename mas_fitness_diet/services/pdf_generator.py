"""In-memory PDF generation with ReportLab (HLD Part II, section 33).

Nothing is written to a persistent filesystem path; the returned BytesIO is
handed directly to the download button or the API response.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from schemas.report import ReportData
from templates.report_styles import (
    HEADER_BACKGROUND,
    PRIMARY_COLOR,
    ROW_BACKGROUND,
    build_styles,
)
from utils.exceptions import ReportGenerationError

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _clean_text(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("\u2011", "-").replace("\u2013", "-")


def _escape(value: Any) -> str:
    from xml.sax.saxutils import escape

    return escape(_clean_text(value))


def _paragraph(text: Any, style) -> Any:
    from reportlab.platypus import Paragraph

    return Paragraph(_escape(text).replace("\n", "<br/>"), style)


def _bullets(items: list[str], style) -> list[Any]:
    return [_paragraph(f"• {item}", style) for item in items if item]


def _humanize(value: Any) -> str:
    text = _clean_text(value)
    return text.replace("_", " ").title() if text else "—"


def _table(
    rows: list[list[Any]],
    widths: list[float],
    styles: dict,
    day_rows: set[int] | None = None,
) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    commands: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(HEADER_BACKGROUND)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C4C8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(ROW_BACKGROUND)]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for row in day_rows or ():
        commands.append(("BACKGROUND", (0, row), (0, row), colors.HexColor(PRIMARY_COLOR)))
    table.setStyle(TableStyle(commands))
    return table


def _header_row(labels: list[str], styles: dict) -> list[Any]:
    return [_paragraph(label, styles["cell_header"]) for label in labels]


def _nutrition_section(report: ReportData, story: list[Any], styles: dict, usable: float) -> None:
    story.append(_paragraph("2. Nutrition plan", styles["section"]))
    plan = report.nutrition
    if plan is None:
        story.append(
            _paragraph("No nutrition plan was generated. See the safety notes below.", styles["body"])
        )
        return

    story.append(_paragraph(plan.strategy, styles["body"]))
    targets = plan.daily_targets
    target_text = (
        f"Estimated daily target — calories: {targets.calories if targets.calories is not None else 'not estimated'}, "
        f"protein: {targets.protein_g if targets.protein_g is not None else 'not estimated'} g, "
        f"carbs: {targets.carbs_g if targets.carbs_g is not None else 'not estimated'} g, "
        f"fat: {targets.fat_g if targets.fat_g is not None else 'not estimated'} g."
    )
    story.append(_paragraph(target_text, styles["body"]))
    if targets.note:
        story.append(_paragraph(targets.note, styles["note"]))

    for table in plan.tables:
        story.append(
            _paragraph(
                f"{_humanize(table.meal)} — {table.kcal_share_pct:g}% of daily calories",
                styles["section"],
            )
        )
        rows = [_header_row(["Sr No", "Option", "Food items with quantity", "Total kcal"], styles)]
        for index, option in enumerate(table.options, start=1):
            rows.append(
                [
                    _paragraph(index, styles["cell"]),
                    _paragraph(option.option, styles["cell"]),
                    _paragraph(option.food_items, styles["cell"]),
                    _paragraph(
                        f"{option.total_kcal:g} kcal" if option.total_kcal is not None else "not estimated",
                        styles["cell"],
                    ),
                ]
            )
        story.append(_table(rows, [30, 130, usable - 230, 70], styles))
        notes = [option.note for option in table.options if option.note]
        story.extend(_bullets(notes, styles["note"]))

    for title, items in (
        ("Nutrition notes", plan.recommendations),
        ("Nutrition safety notes", plan.safety_notes),
    ):
        if items:
            story.append(_paragraph(title, styles["section"]))
            story.extend(_bullets(items, styles["body"]))


def _exercise_lines(entry) -> list[str]:
    lines = []
    for exercise in entry.exercises:
        parts = []
        if exercise.sets:
            parts.append(f"{exercise.sets} sets")
        if exercise.unit == "reps":
            parts.append(f"{exercise.rep_range or '—'} reps")
        elif exercise.unit == "bodyweight":
            parts.append(
                f"{exercise.rep_range} reps" if exercise.rep_range else "bodyweight"
            )
        else:
            minutes = round((exercise.duration_seconds or 0) / 60)
            parts.append(f"{minutes} min" if minutes else f"{exercise.duration_seconds or 0} sec")
            if exercise.intensity:
                parts.append(exercise.intensity)
        if exercise.weight_range:
            parts.append(exercise.weight_range)
        if exercise.why:
            parts.append(exercise.why)
        if exercise.notes:
            parts.append(exercise.notes)
        lines.append(f"{exercise.name}: " + ", ".join(parts))
    return lines or ["Rest day"]


def _fitness_section(report: ReportData, story: list[Any], styles: dict, usable: float) -> None:
    story.append(_paragraph("3. Workout plan", styles["section"]))
    plan = report.fitness
    if plan is None:
        story.append(
            _paragraph("No workout plan was generated. See the safety notes below.", styles["body"])
        )
        return

    story.append(_paragraph(plan.strategy, styles["body"]))
    rows = [_header_row(["Day", "Focus", "Exercises", "Recovery / activity"], styles)]
    day_rows: set[int] = set()
    for entry in plan.weekly_schedule:
        day_rows.add(len(rows))
        label = WEEKDAYS[entry.day - 1] if 1 <= entry.day <= 7 else f"Day {entry.day}"
        rows.append(
            [
                _paragraph(label, styles["day_header"]),
                _paragraph(entry.focus, styles["cell"]),
                _paragraph(" • ".join(_exercise_lines(entry)), styles["cell"]),
                _paragraph(", ".join(entry.alternative_activities) or "—", styles["cell"]),
            ]
        )
    story.append(_table(rows, [64, 92, usable - 276, 120], styles, day_rows))

    for title, items in (
        ("Warm-up", plan.warmup),
        ("Cool-down", plan.cooldown),
        ("Training notes", plan.recommendations),
        ("Workout safety notes", plan.safety_notes),
    ):
        if items:
            story.append(_paragraph(title, styles["section"]))
            story.extend(_bullets(items, styles["body"]))


def generate_pdf(report: ReportData) -> BytesIO:
    """Render a report into an in-memory PDF buffer."""

    try:
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas as canvas_module
        from reportlab.platypus import SimpleDocTemplate, Spacer

        class NumberedCanvas(canvas_module.Canvas):
            """Stamp header/footer once the final page count is known."""

            def __init__(self, *args, request_id: str = "", **kwargs):
                super().__init__(*args, **kwargs)
                self.request_id = request_id
                self._states: list[dict] = []

            def showPage(self):
                self._states.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                total = len(self._states)
                for state in self._states:
                    self.__dict__.update(state)
                    self._decorate(total)
                    canvas_module.Canvas.showPage(self)
                # Canvas.save() would call our showPage() again for the empty
                # accumulator left by the final page, producing a blank page.
                self._doc.SaveToFile(self._filename, self)

            def _decorate(self, total: int):
                width, height = A4
                self.saveState()
                self.setFillColor(HexColor(PRIMARY_COLOR))
                self.setFont("MAS-Bold", 8)
                self.drawString(51, height - 34, "MAS FITNESS & DIET PLANNER")
                self.setFont("MAS", 7)
                self.setFillColorRGB(0.36, 0.42, 0.45)
                footer = (
                    f"Request {self.request_id}  |  "
                    f"Page {self.getPageNumber()} of {total}  |  Informational only"
                )
                self.drawString(51, 26, footer)
                self.drawRightString(width - 51, 26, "Not medical advice")
                self.restoreState()

        styles = build_styles()
        margin = 18 * mm
        usable = A4[0] - 2 * margin
        buffer = BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=margin,
            rightMargin=margin,
            topMargin=20 * mm,
            bottomMargin=18 * mm,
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
                    "Some sections could not be generated safely for this profile. This is not a complete plan.",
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
        metrics = report.metrics
        detail_rows = [
            [_paragraph("Field", styles["cell_header"]), _paragraph("Detail", styles["cell_header"])],
            [_paragraph("Name", styles["cell"]), _paragraph(report.full_name, styles["cell"])],
            [_paragraph("Goal", styles["cell"]), _paragraph(_humanize(report.fitness_goal), styles["cell"])],
            [
                _paragraph("Calorie target", styles["cell"]),
                _paragraph(
                    f"{metrics.get('calorie_target_kcal', 'not estimated')} kcal "
                    f"({_humanize(metrics.get('calorie_adjustment_label'))})",
                    styles["cell"],
                ),
            ],
            [
                _paragraph("Estimated BMR / TDEE", styles["cell"]),
                _paragraph(
                    f"{metrics.get('bmr_kcal', '—')} / {metrics.get('tdee_kcal', '—')} kcal",
                    styles["cell"],
                ),
            ],
        ]
        for label, value in report.profile_details.items():
            detail_rows.append(
                [_paragraph(label, styles["cell"]), _paragraph(value, styles["cell"])]
            )
        extra = [
            ("BMI", f"{metrics.get('bmi', 'not estimated')} ({metrics.get('bmi_category', '—')})"),
            ("Activity factor", metrics.get("activity_factor", "—")),
            ("Body fat (estimate)", metrics.get("body_fat_pct") or "not estimated"),
            ("Season / region", f"{metrics.get('season', '—')} / {metrics.get('region', '—')}"),
            ("Profile summary", report.profile_summary),
        ]
        for label, value in extra:
            detail_rows.append(
                [_paragraph(label, styles["cell"]), _paragraph(value, styles["cell"])]
            )
        story.append(_table(detail_rows, [110, usable - 110], styles))
        story.extend(_bullets(metrics.get("notes", []), styles["note"]))
        if report.safety_notes:
            story.append(_paragraph("Safety notes", styles["section"]))
            story.extend(_bullets(report.safety_notes, styles["note"]))
        if report.general_recommendations:
            story.append(_paragraph("General recommendations", styles["section"]))
            story.extend(_bullets(report.general_recommendations, styles["body"]))

        _nutrition_section(report, story, styles, usable)
        _fitness_section(report, story, styles, usable)

        story.append(Spacer(1, 10))
        story.append(_paragraph("Disclaimer", styles["section"]))
        story.append(_paragraph(report.disclaimer, styles["note"]))

        document.build(
            story,
            canvasmaker=lambda *args, **kwargs: NumberedCanvas(
                *args, request_id=report.request_id, **kwargs
            ),
        )
    except ReportGenerationError:
        raise
    except Exception as exc:
        raise ReportGenerationError() from exc

    pdf_bytes = buffer.getvalue()
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ReportGenerationError("PDF output was empty or unreadable")

    buffer.seek(0)
    return buffer
