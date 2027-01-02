from pathlib import Path

import pytest

from src.modules.s06_content_prep.extraction import RawPage, extract_pages

from .pdf_fixture import ARABIC_FONT, make_pdf

pytest.importorskip("pdfplumber")


def _page(path: Path, **options: object) -> RawPage:
    return extract_pages(make_pdf(path, **options), [1])[0]  # type: ignore[arg-type]


def test_positions_are_fractions_of_the_page_from_the_top_left(tmp_path: Path) -> None:
    raw = _page(tmp_path / "a.pdf")
    word = next(w for w in raw.words if w.text == "Example")
    assert word.bbox[0] == pytest.approx(60 / 600, abs=0.005)
    assert word.bbox[1] < (800 - 700) / 800 < word.bbox[3] + 0.002
    assert all(0 <= v <= 1 for w in raw.words for v in w.bbox)


def test_exponent_and_fraction_are_marked(tmp_path: Path) -> None:
    raw = _page(tmp_path / "a.pdf")
    words = {w.text: w for w in raw.words}
    assert words["2"].script == "raised"
    assert (words["ab"].fraction, words["cd"].fraction) == ("num", "den")
    assert any("(ab)/(cd)" in s.text for s in raw.segments)


def test_drawing_and_printed_number_are_found(tmp_path: Path) -> None:
    raw = _page(tmp_path / "a.pdf")
    assert raw.printed_page_number == "42"
    box = next(d.bbox for d in raw.drawings if d.bbox[0] == pytest.approx(0.5, abs=0.01))
    assert box == pytest.approx((300 / 600, 410 / 800, 420 / 600, 500 / 800), abs=0.005)


def test_large_slanted_stamp_is_kept_out_of_the_words(tmp_path: Path) -> None:
    raw = _page(tmp_path / "a.pdf", watermark=True)
    assert raw.watermark
    assert not any("D" in w.text or "R" in w.text for w in raw.words)
    assert _page(tmp_path / "b.pdf").watermark is None


def test_extraction_gives_the_same_result_twice(tmp_path: Path) -> None:
    path = make_pdf(tmp_path / "a.pdf")
    assert extract_pages(path, [1]) == extract_pages(path, [1])


@pytest.mark.skipif(not ARABIC_FONT.exists(), reason="no Arabic font on this machine")
def test_arabic_stored_left_to_right_is_put_in_reading_order(tmp_path: Path) -> None:
    raw = _page(tmp_path / "a.pdf", arabic="باب درس")
    assert "باب درس" in [s.text for s in raw.segments]


def test_image_is_rendered_only_when_a_folder_is_given(tmp_path: Path) -> None:
    raw = extract_pages(make_pdf(tmp_path / "a.pdf"), [1], image_dir=tmp_path, dpi=72)[0]
    assert raw.image_file and list(tmp_path.glob("*.png"))
