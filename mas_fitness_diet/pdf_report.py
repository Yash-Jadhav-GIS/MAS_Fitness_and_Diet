"""Dynamic, in-memory weekly plan PDF rendering with ReportLab Platypus."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from plan_builder import normalize_options

ACCENT = "#0F766E"
DARK = "#1F2937"
GREY = "#6B7280"
ZEBRA = "#F3F4F6"
CARD_TINT = "#ECFDF5"
MEAL_COLORS = {
    "Breakfast": "#C2410C",
    "Lunch": "#15803D",
    "Snacks": "#7E22CE",
    "Dinner": "#1D4ED8",
}
FONT_DIR = Path(__file__).resolve().parent / "templates" / "fonts"
REGULAR_FONT = FONT_DIR / "DejaVuSans.ttf"
BOLD_FONT = FONT_DIR / "DejaVuSans-Bold.ttf"

_FONTS_REGISTERED = False


def _register_fonts() -> None:
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont("WeeklyPlan", str(REGULAR_FONT)))
    pdfmetrics.registerFont(TTFont("WeeklyPlan-Bold", str(BOLD_FONT)))
    pdfmetrics.registerFontFamily(
        "WeeklyPlan",
        normal="WeeklyPlan",
        bold="WeeklyPlan-Bold",
        italic="WeeklyPlan",
        boldItalic="WeeklyPlan-Bold",
    )
    _FONTS_REGISTERED = True


def _styles() -> dict[str, Any]:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

    _register_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "WeeklyPlanTitle",
            parent=base["Title"],
            fontName="WeeklyPlan-Bold",
            fontSize=24,
            leading=29,
            textColor=colors.HexColor(ACCENT),
            alignment=TA_LEFT,
            spaceAfter=5,
        ),
        "subtitle": ParagraphStyle(
            "WeeklyPlanSubtitle",
            parent=base["Normal"],
            fontName="WeeklyPlan",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor(GREY),
            spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "WeeklyPlanSection",
            parent=base["Heading2"],
            fontName="WeeklyPlan-Bold",
            fontSize=14,
            leading=18,
            textColor=colors.HexColor(ACCENT),
            spaceBefore=8,
            spaceAfter=7,
            keepWithNext=True,
        ),
        "subsection": ParagraphStyle(
            "WeeklyPlanSubsection",
            parent=base["Heading3"],
            fontName="WeeklyPlan-Bold",
            fontSize=10,
            leading=13,
            textColor=colors.HexColor(DARK),
            spaceBefore=6,
            spaceAfter=5,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "WeeklyPlanBody",
            parent=base["BodyText"],
            fontName="WeeklyPlan",
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor(DARK),
            spaceAfter=4,
        ),
        "small": ParagraphStyle(
            "WeeklyPlanSmall",
            parent=base["BodyText"],
            fontName="WeeklyPlan",
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor(GREY),
            spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "WeeklyPlanCell",
            parent=base["BodyText"],
            fontName="WeeklyPlan",
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor(DARK),
            spaceAfter=0,
        ),
        "header": ParagraphStyle(
            "WeeklyPlanTableHeader",
            parent=base["BodyText"],
            fontName="WeeklyPlan-Bold",
            fontSize=7.5,
            leading=9,
            textColor=colors.white,
            spaceAfter=0,
        ),
        "card_value": ParagraphStyle(
            "WeeklyPlanCardValue",
            parent=base["BodyText"],
            fontName="WeeklyPlan-Bold",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor(DARK),
            alignment=1,
            spaceAfter=0,
        ),
        "card_label": ParagraphStyle(
            "WeeklyPlanCardLabel",
            parent=base["BodyText"],
            fontName="WeeklyPlan",
            fontSize=7,
            leading=9,
            textColor=colors.HexColor(GREY),
            alignment=1,
            spaceAfter=0,
        ),
    }


def _p(value: Any, style: Any) -> Any:
    from reportlab.platypus import Paragraph

    text = "" if value is None else str(value)
    text = text.replace("\u2011", "-").replace("\u2013", "-")
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def _trusted_p(markup: str, style: Any) -> Any:
    """Build Paragraph markup assembled only from escaped dynamic values."""
    from reportlab.platypus import Paragraph

    return Paragraph(markup, style)


def _money(value: Any, suffix: str = "") -> str:
    if not isinstance(value, (int, float)):
        return "Not estimated"
    return f"{value:,.0f}{suffix}"


def _table(
    rows: list[list[Any]],
    widths: list[float],
    *,
    header: bool = True,
    repeat_rows: int = 1,
    background: str = ACCENT,
    paddings: int = 5,
) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    table = Table(
        rows,
        colWidths=widths,
        repeatRows=repeat_rows if header else 0,
        hAlign="LEFT",
        splitByRow=1,
    )
    commands: list[Any] = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D1D5DB")),
        ("LEFTPADDING", (0, 0), (-1, -1), paddings),
        ("RIGHTPADDING", (0, 0), (-1, -1), paddings),
        ("TOPPADDING", (0, 0), (-1, -1), paddings),
        ("BOTTOMPADDING", (0, 0), (-1, -1), paddings),
        ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1),
         [colors.white, colors.HexColor(ZEBRA)]),
    ]
    if header:
        commands.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(background)))
    table.setStyle(TableStyle(commands))
    return table


def _section_heading(text: str, styles: dict[str, Any]) -> Any:
    return _p(text, styles["section"])


def _stat_card(label: str, value: str, styles: dict[str, Any]) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Flowable

    class StatCard(Flowable):
        def __init__(self):
            super().__init__()
            self.width = 124
            self.height = 43
            self.value = _p(value, styles["card_value"])
            self.label = _p(label, styles["card_label"])

        def draw(self):
            self.canv.setFillColor(colors.HexColor(CARD_TINT))
            self.canv.setStrokeColor(colors.HexColor("#D1FAE5"))
            self.canv.roundRect(0, 0, self.width, self.height, 5, fill=1, stroke=1)
            self.value.wrap(self.width - 8, 17)
            self.value.drawOn(self.canv, 4, 20)
            self.label.wrap(self.width - 8, 12)
            self.label.drawOn(self.canv, 4, 6)

    return StatCard()


def _meal_columns(plan: dict[str, Any]) -> list[str]:
    options = plan["options"]
    if not options["include_diet"]:
        return []
    return [slot for slot in options["meal_slots"] if slot in plan.get("meals", {})]


def dashboard_section(plan: dict[str, Any], styles: dict[str, Any], width: float) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.platypus import CondPageBreak, Spacer, Table, TableStyle

    options = plan["options"]
    calories = plan.get("calories", {})
    story: list[Any] = []
    title = f"{plan.get('name') or 'Your'}'s Weekly Plan"
    story.extend(
        [
            _p(title, styles["title"]),
            _p(
                " · ".join(
                    str(item) for item in
                    (plan.get("goal"), plan.get("city"), plan.get("season"), plan.get("date"))
                    if item
                ),
                styles["subtitle"],
            ),
        ]
    )

    hero_rows = [[
        _trusted_p(
            f"<font size='25' color='{ACCENT}'><b>{_money(calories.get('target'))}</b></font>"
            "<br/><font size='9'>kcal / day</font>",
            styles["body"],
        ),
        _trusted_p(
            "<br/>".join(
                f"<font color='{color}'><b>●</b></font> {label}: "
                f"{_money(calories.get(key), ' g')}"
                for label, key, color in (
                    ("Protein", "protein_g", "#C2410C"),
                    ("Carbs", "carbs_g", "#15803D"),
                    ("Fat", "fat_g", "#1D4ED8"),
                )
            ),
            styles["body"],
        ),
    ]]
    hero = Table(hero_rows, colWidths=[width * 0.43, width * 0.57])
    hero.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(CARD_TINT)),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#A7F3D0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.extend([hero, Spacer(1, 8)])

    adjustment = calories.get("deficit")
    adjustment_text = "Not estimated"
    if isinstance(adjustment, (int, float)):
        sign = "+" if adjustment > 0 else "−" if adjustment < 0 else ""
        adjustment_text = f"{sign}{abs(adjustment):,.0f} kcal"
    cards = [
        _stat_card("BMI", _money(calories.get("bmi")), styles),
        _stat_card("TDEE kcal", _money(calories.get("tdee")), styles),
        _stat_card("Target kcal", _money(calories.get("target")), styles),
        _stat_card("Daily adjustment", adjustment_text, styles),
    ]
    cards_table = Table([cards], colWidths=[width / 4] * 4)
    cards_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.extend([cards_table, Spacer(1, 6), CondPageBreak(90)])

    story.append(_section_heading("Your week at a glance", styles))
    slots = _meal_columns(plan)
    show_workout = options["include_workout"]
    columns = ["Day"] + (["Workout"] if show_workout else []) + slots
    widths_by_name = {
        "Day": 58,
        "Workout": 112 if slots else width - 58,
        "Breakfast": 76,
        "Lunch": 76,
        "Snacks": 68,
        "Dinner": 76,
    }
    fixed_widths = [widths_by_name[name] for name in columns]
    ratio = width / sum(fixed_widths) if fixed_widths else 1
    widths = [item * ratio for item in fixed_widths]
    rows = [[_p(name, styles["header"]) for name in columns]]
    for day in plan.get("weekly_schedule", [])[: options["plan_days"]]:
        values = [day.get("day", "")]
        if show_workout:
            values.append(day.get("workout", ""))
        values.extend(day.get(slot, "") for slot in slots)
        rows.append([_p(value, styles["cell"]) for value in values])
    if len(rows) == 1:
        rows.append([_p("No weekly schedule available.", styles["cell"]) for _ in columns])
    story.append(_table(rows, widths))
    if slots:
        story.append(
            _p(
                f"Sample picks from your {options['options_per_meal']} options per meal. "
                "Swap any option for another in the same slot.",
                styles["small"],
            )
        )

    seasonal = plan.get("seasonal") or {}
    if options["include_seasonal"] and (
        seasonal.get("fruits") or seasonal.get("vegetables") or seasonal.get("nutrients")
    ):
        seasonal_rows = [
            [_p(f"In season · {plan.get('season', '')} · {plan.get('city', '')}", styles["header"])],
            [_p("Fruits: " + (", ".join(seasonal.get("fruits", [])) or "—"), styles["cell"])],
            [_p("Vegetables: " + (", ".join(seasonal.get("vegetables", [])) or "—"), styles["cell"])],
        ]
        if seasonal.get("nutrients"):
            seasonal_rows.append([_p("Key nutrients: " + seasonal["nutrients"], styles["cell"])])
        story.extend([Spacer(1, 6), _table(seasonal_rows, [width])])
    return story


def profile_section(plan: dict[str, Any], styles: dict[str, Any], width: float) -> list[Any]:
    from reportlab.platypus import CondPageBreak, Spacer

    profile = plan.get("profile") or {}
    measurements = plan.get("measurements") or {}
    story = [CondPageBreak(75), _section_heading("Profile & body analysis", styles)]
    profile_fields = (
        ("Age", profile.get("age")),
        ("Gender", profile.get("gender")),
        ("Target weight", f"{profile['target_weight_kg']} kg" if profile.get("target_weight_kg") else None),
        ("Diet", profile.get("diet_type")),
        ("Training", profile.get("training")),
        ("Experience", profile.get("experience")),
    )
    rows = [[_p("Field", styles["header"]), _p("Detail", styles["header"])]]
    for label, value in profile_fields:
        if value is not None and value != "":
            rows.append([_p(label, styles["cell"]), _p(value, styles["cell"])])
    story.append(_table(rows, [width * 0.34, width * 0.66]))

    measurement_fields = [
        ("Waist", measurements.get("waist"), "cm"),
        ("Belly", measurements.get("belly"), "cm"),
        ("Waist-hip ratio", measurements.get("waist_hip_ratio"), ""),
        ("Hip", measurements.get("hip"), "cm"),
        ("Chest", measurements.get("chest"), "cm"),
        ("Body fat (estimate)", measurements.get("body_fat_pct"), "%"),
    ]
    visible_measurements = [(name, value, unit) for name, value, unit in measurement_fields if value is not None]
    if visible_measurements:
        story.extend([_section_heading("Body analysis", styles)])
        body_rows = [[_p("Measure", styles["header"]), _p("Value", styles["header"])]]
        for label, value, unit in visible_measurements:
            suffix = " (elevated)" if label == "Waist-hip ratio" and measurements.get("waist_hip_elevated") else ""
            body_rows.append(
                [_p(label, styles["cell"]), _p(f"{value}{unit}{suffix}", styles["cell"])]
            )
        story.append(_table(body_rows, [width * 0.45, width * 0.55]))
        if measurements.get("waist_hip_ratio") is not None:
            story.append(
                _p(
                    "Waist-hip ratio is a screening estimate, not a diagnosis. "
                    "Targeted exercise cannot reduce fat from one specific area.",
                    styles["small"],
                )
            )

    calories = plan.get("calories") or {}
    if plan["options"]["include_diet"] and _meal_columns(plan):
        story.extend([_section_heading("Calorie plan", styles)])
        target = calories.get("target")
        tdee = calories.get("tdee")
        adjustment = calories.get("deficit")
        expression = f"Target = TDEE {_money(tdee, ' kcal')}"
        if isinstance(adjustment, (int, float)):
            operation = "−" if adjustment < 0 else "+"
            expression += f" {operation} {_money(abs(adjustment), ' kcal')}"
        if target is not None:
            expression += f" = {_money(target, ' kcal/day')}"
        story.append(_p(expression, styles["body"]))
        if isinstance(adjustment, (int, float)) and adjustment < 0:
            expected_loss = abs(adjustment) * 7 / 7700
            story.append(_p(f"Estimated loss: approximately {expected_loss:.2f} kg/week.", styles["small"]))

        split = calories.get("meal_split") or {}
        meal_rows = [[_p("Meal", styles["header"]), _p("% of calories", styles["header"]), _p("Target kcal", styles["header"])]]
        total_share = 0.0
        for slot in _meal_columns(plan):
            share = split.get(slot, 0)
            total_share += share
            meal_rows.append(
                [
                    _p(slot, styles["cell"]),
                    _p(f"{share * 100:.1f}%", styles["cell"]),
                    _p(_money(target * share) if isinstance(target, (int, float)) else "Not estimated", styles["cell"]),
                ]
            )
        meal_rows.append(
            [
                _p("Total", styles["header"]),
                _p(f"{total_share * 100:.1f}%", styles["header"]),
                _p(_money(target) if isinstance(target, (int, float)) else "Not estimated", styles["header"]),
            ]
        )
        story.append(_table(meal_rows, [width * 0.36, width * 0.30, width * 0.34]))
    story.append(Spacer(1, 4))
    return story


def meal_table(
    slot: str,
    options: list[dict[str, Any]],
    target_kcal: float | None,
    styles: dict[str, Any],
    width: float,
) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.platypus import CondPageBreak, Table, TableStyle

    color = MEAL_COLORS.get(slot, ACCENT)
    target = f" ~{target_kcal:.0f} kcal" if isinstance(target_kcal, (int, float)) else ""
    heading = _trusted_p(
        f"<font color='{color}'>●</font> {escape(slot)}{target}",
        styles["subsection"],
    )
    rows = [[_p(label, styles["header"]) for label in ("Sr", "Option", "Food items with quantity", "kcal")]]
    for index, option in enumerate(options, start=1):
        rows.append(
            [
                _p(index, styles["cell"]),
                _p(option.get("name", ""), styles["cell"]),
                _p(option.get("items", ""), styles["cell"]),
                _p(_money(option.get("kcal")), styles["cell"]),
            ]
        )
    table = _table(rows, [width * 0.07, width * 0.22, width * 0.57, width * 0.14])
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), colors.HexColor(color))]))
    return [CondPageBreak(52), heading, table]


def diet_section(plan: dict[str, Any], styles: dict[str, Any], width: float) -> list[Any]:
    from reportlab.platypus import CondPageBreak

    story = [CondPageBreak(65), _section_heading("Diet plan", styles)]
    calories = plan.get("calories") or {}
    target = calories.get("target")
    for slot in _meal_columns(plan):
        share = (calories.get("meal_split") or {}).get(slot)
        meal_target = target * share if target is not None and share is not None else None
        story.extend(
            meal_table(slot, plan.get("meals", {}).get(slot, []), meal_target, styles, width)
        )
    return story


def workout_card(
    index: int,
    workout: dict[str, Any],
    styles: dict[str, Any],
    width: float,
) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    rows = [[
        _p(f"Day {index} · {workout.get('title', '')}", styles["header"]),
        _p("", styles["header"]),
        _p("", styles["header"]),
        _p("", styles["header"]),
    ]]
    rows.append([_p(label, styles["header"]) for label in ("Exercise", "Sets", "Reps / Time", "Weight")])
    for exercise in workout.get("exercises", []):
        rows.append(
            [
                _p(exercise.get("name", ""), styles["cell"]),
                _p(exercise.get("sets") if exercise.get("sets") is not None else "—", styles["cell"]),
                _p(exercise.get("reps") or "—", styles["cell"]),
                _p(exercise.get("weight") or "—", styles["cell"]),
            ]
        )
    card = Table(
        rows,
        colWidths=[width * 0.43, width * 0.12, width * 0.23, width * 0.22],
        repeatRows=2,
        splitByRow=1,
    )
    card.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (-1, 0)),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(ACCENT)),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#115E59")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D1D5DB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("ROWBACKGROUNDS", (0, 2), (-1, -1), [colors.white, colors.HexColor(ZEBRA)]),
            ]
        )
    )
    return card


def workout_section(plan: dict[str, Any], styles: dict[str, Any], width: float) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.platypus import CondPageBreak, Paragraph, Spacer, Table, TableStyle

    workouts = plan.get("workouts", [])
    count = plan["options"]["workout_days"]
    if count <= 0:
        return []
    story = [
        CondPageBreak(80),
        _section_heading(f"Workout plan · {count} days/week", styles),
        _p("Warm-up and cool-down", styles["subsection"]),
    ]
    fitness = plan.get("fitness") or {}
    warmup = fitness.get("warmup") or []
    cooldown = fitness.get("cooldown") or []
    if warmup or cooldown:
        story.append(
            _p(
                "Warm-up: " + (", ".join(warmup) or "Not specified")
                + "<br/>Cool-down: " + (", ".join(cooldown) or "Not specified"),
                styles["body"],
            )
        )
    story.append(_p("Each card: exercise · sets · reps / time · weight range.", styles["small"]))
    cards = [
        workout_card(index, workout, styles, (width - 10) / 2)
        for index, workout in enumerate(workouts[:count], start=1)
    ]
    grid_rows = []
    for index in range(0, len(cards), 2):
        right = cards[index + 1] if index + 1 < len(cards) else Paragraph("", styles["body"])
        grid_rows.append([cards[index], right])
    grid = Table(grid_rows, colWidths=[width / 2, width / 2], hAlign="LEFT", splitByRow=1)
    grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("BACKGROUND", (1, -1), (1, -1), colors.white),
            ]
        )
    )
    story.extend([grid, Spacer(1, 5)])

    tips = list(plan.get("tips", []))
    if plan.get("options", {}).get("rest_day_style") == "hide":
        tips = [tip for tip in tips if "rest day" not in tip.casefold()]
    safety = list(plan.get("safety", []))
    if tips or safety:
        story.append(_p("Tips, safety and tracking", styles["subsection"]))
        for title, items in (("Recommendations", tips), ("Safety notes", safety)):
            if items:
                story.append(_p(title, styles["body"]))
                story.extend(
                    _p(f"• {item}", styles["small"])
                    for item in items
                )
    return story


def checkin_section(plan: dict[str, Any], styles: dict[str, Any], width: float) -> list[Any]:
    from reportlab.platypus import CondPageBreak

    weeks = plan["options"]["checkin_weeks"]
    rows = [[_p(label, styles["header"]) for label in ("Week", "Date", "Weight (kg)", "Waist (cm)", "Energy (1-5)", "Done")]]
    rows.extend(
        [
            _p(f"Week {week}", styles["cell"]),
            _p("", styles["cell"]),
            _p("", styles["cell"]),
            _p("", styles["cell"]),
            _p("", styles["cell"]),
            _p("☐", styles["cell"]),
        ]
        for week in range(1, weeks + 1)
    )
    return [
        CondPageBreak(55),
        _section_heading("Weekly check-in", styles),
        _table(rows, [width * ratio for ratio in (0.18, 0.20, 0.17, 0.17, 0.18, 0.10)]),
    ]


SECTION_ORDER = (
    ("include_dashboard", dashboard_section),
    ("include_profile", profile_section),
    ("include_diet", diet_section),
    ("include_workout", workout_section),
    ("include_checkin", checkin_section),
)


class NumberedCanvas:
    """Lazy canvas subclass factory to keep ReportLab optional at import time."""

    @staticmethod
    def create(request_id: str):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen.canvas import Canvas

        class _NumberedCanvas(Canvas):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.request_id = request_id
                self._saved_page_states: list[dict[str, Any]] = []

            def showPage(self):
                self._saved_page_states.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                total = len(self._saved_page_states)
                for state in self._saved_page_states:
                    self.__dict__.update(state)
                    self.saveState()
                    self.setFillColor(colors.HexColor(GREY))
                    self.setFont("WeeklyPlan", 8)
                    footer = (
                        f"Request {self.request_id} · Informational only, not medical advice. "
                        f"Consult a professional before starting. Page {self.getPageNumber()} of {total}"
                    )
                    self.drawCentredString(A4[0] / 2, 7 * 2.8346, footer)
                    self.restoreState()
                    Canvas.showPage(self)
                self._doc.SaveToFile(self._filename, self)

        return _NumberedCanvas


def build_plan_pdf(plan: dict[str, Any]) -> bytes:
    """Render a PDF-ready plan dictionary into in-memory PDF bytes."""

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Spacer

    _register_fonts()
    options = normalize_options(plan.get("options"))
    if options["workout_days"] is None:
        options["workout_days"] = max(1, len(plan.get("workouts", [])))
    if (
        options["include_workout"]
        and plan.get("workouts")
        and options["workout_days"] > len(plan["workouts"])
    ):
        raise ValueError("workout_days exceeds the number of generated workout cards")
    prepared = {**plan, "options": options}
    width = A4[0] - 30 * mm
    styles = _styles()
    story: list[Any] = []
    for flag, builder in SECTION_ORDER:
        if options[flag]:
            section = builder(prepared, styles, width)
            if section:
                story.extend(section)
                story.append(Spacer(1, 14))
    if not story:
        story.append(_p("No sections selected for this plan.", styles["body"]))

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
        title=f"{plan.get('name') or 'Weekly'} Weekly Plan",
        author="MAS Fitness & Diet Planner",
    )
    document.build(
        story,
        canvasmaker=NumberedCanvas.create(str(plan.get("request_id", ""))),
    )
    result = buffer.getvalue()
    if not result.startswith(b"%PDF"):
        raise ValueError("ReportLab did not produce a valid PDF")
    return result


def pdf_page_count(pdf_bytes: bytes) -> int:
    """Return the number of pages using pypdf."""

    from pypdf import PdfReader

    return len(PdfReader(BytesIO(pdf_bytes)).pages)


if __name__ == "__main__":
    fixture = Path(__file__).resolve().parent / "tests" / "fixtures" / "pdf_sample_plan.json"
    with fixture.open("r", encoding="utf-8") as source:
        sample_plan = json.load(source)
    output = Path(__file__).resolve().parent / "sample_plan.pdf"
    output.write_bytes(build_plan_pdf(sample_plan))
    print(f"Wrote {output}")
