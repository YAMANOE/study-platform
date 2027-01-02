"""The ministry's draft stamp is left out of the page picture, and nothing else is."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from src.modules.s06_content_prep.extraction import render_page, render_pages
from src.modules.s06_content_prep.stamp import STAMPS, is_stamp_writing, spells_stamp

from .pdf_fixture import ARABIC_FONT

pytest.importorskip("pypdfium2")

STAMP = STAMPS[0]


def _pdf(path: Path, draw: Callable[[Any], None], *, sheets: int = 1) -> Path:
    canvas_module = pytest.importorskip("reportlab.pdfgen.canvas")
    pdfmetrics = pytest.importorskip("reportlab.pdfbase.pdfmetrics")
    ttfonts = pytest.importorskip("reportlab.pdfbase.ttfonts")
    pdfmetrics.registerFont(ttfonts.TTFont("Arabic", str(ARABIC_FONT)))
    page = canvas_module.Canvas(str(path), pagesize=(600, 800))
    for _ in range(sheets):
        page.setFont("Helvetica", 12)
        page.drawString(60, 700, "Seen")
        page.rect(300, 300, 120, 90, fill=1)
        draw(page)
        page.showPage()
    page.save()
    return path


def _slanted(page: Any, text: str, *, size: float = 90, angle: float = 45) -> None:
    page.saveState()
    page.translate(120, 150)
    page.rotate(angle)
    page.setFont("Arabic", size)
    page.setFillGray(0.8)
    page.drawString(0, 0, text)
    page.restoreState()


def _stamp_in_form(page: Any) -> None:
    """As the book files hold it: the stamp inside its own form, placed slanted on the page."""
    if not page.hasForm("stamp"):
        page.beginForm("stamp")
        page.setFont("Arabic", 90)
        page.setFillGray(0.8)
        page.drawString(0, 0, STAMP[::-1])
        page.endForm()
    page.saveState()
    page.translate(120, 150)
    page.rotate(45)
    page.doForm("stamp")
    page.restoreState()


def _picture(pdf: Path, out: Path, **options: Any) -> Any:
    image_module = pytest.importorskip("PIL.Image")
    render_page(pdf, 1, out, dpi=72, **options)
    return image_module.open(out).convert("L")


def _dark(picture: Any) -> int:
    return sum(1 for value in picture.tobytes() if value < 250)  # noqa: PLR2004


@pytest.mark.parametrize("draw", [lambda page: _slanted(page, STAMP[::-1]), _stamp_in_form], ids=["bare text", "in a form"])
def test_the_stamp_is_left_out_of_the_picture_and_the_rest_stays(tmp_path: Path, draw: Callable[[Any], None]) -> None:
    plain = _picture(_pdf(tmp_path / "plain.pdf", lambda _: None), tmp_path / "plain.png")
    stamped = _pdf(tmp_path / "stamped.pdf", draw)
    kept = _picture(stamped, tmp_path / "kept.png", keep_stamp=True)
    clean = _picture(stamped, tmp_path / "clean.png")
    assert _dark(kept) > _dark(plain)
    assert clean.tobytes() == plain.tobytes()


@pytest.mark.parametrize(
    "draw",
    [
        lambda page: _slanted(page, "مراجعة الوحدة"[::-1]),
        lambda page: _slanted(page, STAMP[::-1], size=30),
        lambda page: _slanted(page, STAMP[::-1], angle=0),
    ],
    ids=["other words", "small", "not slanted"],
)
def test_slanted_or_large_text_that_is_not_the_stamp_stays(tmp_path: Path, draw: Callable[[Any], None]) -> None:
    pdf = _pdf(tmp_path / "book.pdf", draw)
    kept = _picture(pdf, tmp_path / "kept.png", keep_stamp=True)
    clean = _picture(pdf, tmp_path / "clean.png")
    assert clean.tobytes() == kept.tobytes()


def test_a_form_that_holds_the_stamp_and_a_drawing_stays(tmp_path: Path) -> None:
    def draw(page: Any) -> None:
        page.beginForm("mixed")
        page.setFont("Arabic", 90)
        page.drawString(0, 0, STAMP[::-1])
        page.rect(0, 100, 50, 50, fill=1)
        page.endForm()
        page.saveState()
        page.translate(120, 150)
        page.rotate(45)
        page.doForm("mixed")
        page.restoreState()

    pdf = _pdf(tmp_path / "book.pdf", draw)
    kept = _picture(pdf, tmp_path / "kept.png", keep_stamp=True)
    assert _picture(pdf, tmp_path / "clean.png").tobytes() == kept.tobytes()


def test_many_sheets_are_drawn_from_one_opening_and_counted(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "book.pdf", _stamp_in_form, sheets=3)
    done = list(render_pages(pdf, [1, 3], lambda number: tmp_path / f"p{number}.png", dpi=36))
    assert done == [(1, 1), (3, 1)]
    assert (tmp_path / "p1.png").is_file() and (tmp_path / "p3.png").is_file()


def test_the_file_is_not_changed(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "book.pdf", _stamp_in_form)
    before = pdf.read_bytes()
    render_page(pdf, 1, tmp_path / "p.png", dpi=36)
    assert pdf.read_bytes() == before


def test_a_stamp_split_into_words_and_printed_twice_is_left_out(tmp_path: Path) -> None:
    def draw(page: Any) -> None:
        page.beginForm("twice")
        page.setFont("Arabic", 90)
        page.setFillGray(0.8)
        for line in (0, 200):
            for at, word in zip((0, 250, 600), STAMP.split()[::-1], strict=True):
                page.drawString(at, line, word[::-1])
        page.endForm()
        page.saveState()
        page.translate(60, 60)
        page.rotate(45)
        page.doForm("twice")
        page.restoreState()

    plain = _picture(_pdf(tmp_path / "plain.pdf", lambda _: None), tmp_path / "plain.png")
    assert _picture(_pdf(tmp_path / "book.pdf", draw), tmp_path / "clean.png").tobytes() == plain.tobytes()


def test_a_stamp_is_known_whatever_order_the_file_keeps_its_letters_in() -> None:
    assert spells_stamp(["ديق دادعإلا ةعجارملاو"])
    assert spells_stamp(["قيد اإلعداد والمراجعة"])
    assert spells_stamp(["ةعجارملاو", "", "ةعجارملاو", "دادعإلا ", "ديق "])
    assert spells_stamp([STAMP, STAMP])
    assert not spells_stamp(["قيد المراجعة"])
    assert not spells_stamp(["قيد", "الإعداد"])
    assert not spells_stamp([STAMP, "الوحدة"])
    assert not spells_stamp([])
    assert is_stamp_writing(81, 67.0, 45.2)
    assert not is_stamp_writing(81, 1.0, 0.0)
    assert not is_stamp_writing(12, 1.0, 1.0)
