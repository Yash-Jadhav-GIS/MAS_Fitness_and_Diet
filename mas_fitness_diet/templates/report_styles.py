"""Reusable ReportLab styles and palette for the PDF report.

A bundled Unicode TrueType font avoids the square-glyph problem for names and
food terms outside Latin-1.
"""

from __future__ import annotations

from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONT_REGULAR = FONT_DIR / "DejaVuSans.ttf"
FONT_BOLD = FONT_DIR / "DejaVuSans-Bold.ttf"

_REGISTERED = False


def _register_fonts() -> tuple[str, str]:
    global _REGISTERED
    if not _REGISTERED:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        pdfmetrics.registerFont(TTFont("MAS", str(FONT_REGULAR)))
        pdfmetrics.registerFont(TTFont("MAS-Bold", str(FONT_BOLD)))
        pdfmetrics.registerFontFamily(
            "MAS", normal="MAS", bold="MAS-Bold", italic="MAS", boldItalic="MAS-Bold"
        )
        _REGISTERED = True
    return "MAS", "MAS-Bold"


def build_styles() -> dict:
    """Create the style dictionary used by the PDF generator."""

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

    regular, bold = _register_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "MasTitle",
            parent=base["Title"],
            fontName=bold,
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#13505B"),
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "MasSubtitle",
            parent=base["Normal"],
            fontName=regular,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#5B6B73"),
            alignment=TA_CENTER,
            spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "MasSection",
            parent=base["Heading2"],
            fontName=bold,
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#13505B"),
            spaceBefore=10,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "MasBody",
            parent=base["BodyText"],
            fontName=regular,
            fontSize=9,
            leading=12,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "cell": ParagraphStyle(
            "MasCell",
            parent=base["BodyText"],
            fontName=regular,
            fontSize=7.5,
            leading=9.5,
            spaceAfter=0,
        ),
        "cell_header": ParagraphStyle(
            "MasCellHeader",
            parent=base["BodyText"],
            fontName=bold,
            fontSize=8,
            leading=10,
            textColor=colors.white,
            spaceAfter=0,
        ),
        "day_header": ParagraphStyle(
            "MasDayHeader",
            parent=base["BodyText"],
            fontName=bold,
            fontSize=8,
            leading=10,
            textColor=colors.white,
            spaceAfter=0,
        ),
        "note": ParagraphStyle(
            "MasNote",
            parent=base["BodyText"],
            fontName=regular,
            fontSize=8,
            leading=10.5,
            textColor=colors.HexColor("#6B4F2A"),
            spaceAfter=4,
        ),
    }


PRIMARY_COLOR = "#13505B"
HEADER_BACKGROUND = "#13505B"
ROW_BACKGROUND = "#F1F5F6"
AVAILABLE_WIDTH = 493  # A4 (595.3 pt) minus 18 mm side margins; see pdf_generator.
