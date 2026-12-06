"""Reusable ReportLab styles and palette for the PDF report."""

from __future__ import annotations


def build_styles() -> dict:
    """Create the style dictionary used by the PDF generator.

    ReportLab is imported lazily so importing graph modules does not require
    the PDF dependency to be present.
    """

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "MasTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#13505B"),
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "MasSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#5B6B73"),
            alignment=TA_CENTER,
            spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "MasSection",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#13505B"),
            spaceBefore=10,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "MasBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "cell": ParagraphStyle(
            "MasCell",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=9.5,
            spaceAfter=0,
        ),
        "cell_header": ParagraphStyle(
            "MasCellHeader",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
            spaceAfter=0,
        ),
        "note": ParagraphStyle(
            "MasNote",
            parent=base["BodyText"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=10.5,
            textColor=colors.HexColor("#6B4F2A"),
            spaceAfter=4,
        ),
    }


PRIMARY_COLOR = "#13505B"
HEADER_BACKGROUND = "#13505B"
ROW_BACKGROUND = "#F1F5F6"
AVAILABLE_WIDTH = 523
