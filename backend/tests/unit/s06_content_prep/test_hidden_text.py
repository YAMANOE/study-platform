"""Pages that hold text a reader cannot see, and pages where a digit stands in the band of the page number."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from src.modules.s06_content_prep.extraction import RawPage, extract_pages

pytest.importorskip("pdfplumber")


def _extract(path: Path, draw: Callable[[Any], None]) -> RawPage:
    canvas_module = pytest.importorskip("reportlab.pdfgen.canvas")
    page = canvas_module.Canvas(str(path), pagesize=(600, 800))
    page.setFont("Helvetica", 12)
    page.drawString(60, 700, "Seen")
    draw(page)
    page.showPage()
    page.save()
    return extract_pages(path, [1])[0]


def _clipped(page: Any) -> None:
    page.saveState()
    area = page.beginPath()
    area.rect(300, 300, 100, 100)
    page.clipPath(area, stroke=0, fill=0)
    page.drawString(310, 350, "Inside")
    page.drawString(60, 350, "Ghost")
    page.restoreState()


def _mode(page: Any) -> None:
    text = page.beginText(60, 350)
    text.setTextRenderMode(3)
    text.textOut("Ghost")
    page.drawText(text)


def _transparent(page: Any) -> None:
    page.saveState()
    page.setFillAlpha(0)
    page.drawString(60, 350, "Ghost")
    page.restoreState()


def _white(page: Any) -> None:
    page.setFillColorRGB(1, 1, 1)
    page.drawString(60, 350, "Ghost")


def _covered(page: Any) -> None:
    page.drawString(60, 350, "Ghost")
    page.setFillColorRGB(0.9, 0.8, 0.8)
    page.rect(40, 330, 200, 60, stroke=0, fill=1)


@pytest.mark.parametrize(
    ("draw", "reason"),
    [
        (_clipped, "clipped"),
        (lambda page: page.drawString(-200, 350, "Ghost"), "outside_page"),
        (_mode, "invisible_mode"),
        (_transparent, "transparent"),
        (_white, "no_ink"),
        (_covered, "no_ink"),
    ],
)
def test_text_that_does_not_show_is_left_out_and_counted(tmp_path: Path, draw: Callable[[Any], None], reason: str) -> None:
    raw = _extract(tmp_path / "a.pdf", draw)
    assert raw.hidden_glyphs == {reason: 5}
    assert [w.text for w in raw.words] == (["Seen", "Inside"] if draw is _clipped else ["Seen"])


def test_white_text_on_a_dark_ground_is_kept(tmp_path: Path) -> None:
    def draw(page: Any) -> None:
        page.rect(40, 330, 200, 60, stroke=0, fill=1)
        page.setFillColorRGB(1, 1, 1)
        page.drawString(60, 350, "Title")

    raw = _extract(tmp_path / "a.pdf", draw)
    assert raw.hidden_glyphs == {}
    assert "Title" in [w.text for w in raw.words]


def _number(page: Any) -> None:
    page.setFont("Helvetica-Bold", 14)
    page.drawString(550, 40, "125")
    page.setFont("Helvetica", 10)


def test_the_page_number_is_found_beside_the_denominator_of_the_last_line(tmp_path: Path) -> None:
    def draw(page: Any) -> None:
        _number(page)
        page.drawString(202, 62, "7")
        page.line(198, 59, 214, 59)
        page.drawString(202, 49, "3")

    raw = _extract(tmp_path / "a.pdf", draw)
    assert next(w for w in raw.words if w.text == "3").fraction == "den"
    assert raw.printed_page_number == "125"


def test_the_page_number_is_found_beside_a_label_of_a_figure(tmp_path: Path) -> None:
    def draw(page: Any) -> None:
        _number(page)
        page.drawString(300, 48, "2")
        page.drawString(400, 48, "4")

    raw = _extract(tmp_path / "a.pdf", draw)
    assert raw.printed_page_number == "125"
    assert raw.printed_page_number_word is not None and raw.words[raw.printed_page_number_word].text == "125"


def test_two_equal_candidates_leave_the_page_without_a_number(tmp_path: Path) -> None:
    def draw(page: Any) -> None:
        page.drawString(60, 40, "12")
        page.drawString(526.6, 40, "13")

    assert _extract(tmp_path / "a.pdf", draw).printed_page_number is None
