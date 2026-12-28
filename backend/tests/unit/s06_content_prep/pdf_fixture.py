"""A small synthetic page: heading, formula with a fraction and an exponent, a figure, a page number and a stamp."""

from pathlib import Path

import pytest

ARABIC_FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def make_pdf(path: Path, *, arabic: str | None = None, watermark: bool = False) -> Path:
    canvas_module = pytest.importorskip("reportlab.pdfgen.canvas")
    page = canvas_module.Canvas(str(path), pagesize=(600, 800))
    page.setFont("Helvetica", 16)
    page.drawString(60, 700, "Example")
    page.setFont("Helvetica", 12)
    page.drawString(60, 640, "y = x")
    page.setFont("Helvetica", 7)
    page.drawString(89, 646, "2")
    page.setFont("Helvetica", 12)
    page.drawString(204, 608, "ab")
    page.line(200, 603, 224, 603)
    page.drawString(204, 591, "cd")
    page.rect(300, 300, 120, 90)
    page.setFont("Helvetica", 12)
    page.drawString(540, 30, "42")
    if arabic:
        pdfmetrics = pytest.importorskip("reportlab.pdfbase.pdfmetrics")
        ttfonts = pytest.importorskip("reportlab.pdfbase.ttfonts")
        pdfmetrics.registerFont(ttfonts.TTFont("Arabic", str(ARABIC_FONT)))
        page.setFont("Arabic", 14)
        page.drawString(60, 500, arabic[::-1])
    if watermark:
        page.saveState()
        page.translate(150, 200)
        page.rotate(45)
        page.setFont("Helvetica", 90)
        page.drawString(0, 0, "DRAFT")
        page.restoreState()
    page.showPage()
    page.save()
    return path
