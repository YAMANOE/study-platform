"""Where a page opens for its buttons. The pages are drawn here: bars for lines of print. Nothing is from a book."""

from typing import Any

import numpy as np
import pytest

from src.modules.s06_content_prep.page_layout import lay_out

WIDTH, HEIGHT = 1000, 1400
Span = tuple[float, float]


class Sheet:
    """A white page with what is printed on it, and its record."""

    def __init__(self) -> None:
        self.pixels = np.full((HEIGHT, WIDTH, 3), 255, np.uint8)
        self.elements: list[dict[str, Any]] = []

    def fill(self, box: tuple[float, float, float, float], colour: int | tuple[int, int, int] = 20) -> None:
        left, top, right, bottom = box
        self.pixels[round(top * HEIGHT) : round(bottom * HEIGHT), round(left * WIDTH) : round(right * WIDTH)] = colour

    def add(self, key: str, kind: str, box: tuple[float, float, float, float], *, ink: bool = True, **more: Any) -> None:
        if ink:
            self.fill(box)
            # No two rows of print are alike.
            self.pixels[round(box[1] * HEIGHT) + 1 : round(box[3] * HEIGHT) : 2][
                :, round(box[0] * WIDTH) : round(box[2] * WIDTH)
            ] = 90
        parent = more.pop("parent", None)
        self.elements.append(
            {
                "id": f"B/p001/{key}",
                "parent_id": parent and f"B/p001/{parent}",
                "type": kind,
                "bbox": list(box),
                "text": "",
                "reading_order": len(self.elements),
                **more,
            }
        )

    def lay_out(self) -> dict[str, Any]:
        return lay_out(self.pixels, {"elements": self.elements})

    def inked(self, rows: Span, across: Span = (0, 1)) -> bool:
        part = self.pixels[
            round(rows[0] * HEIGHT) : round(rows[1] * HEIGHT) + 1, round(across[0] * WIDTH) : round(across[1] * WIDTH)
        ]
        return bool((part.min(axis=2) < 232).any())


def keys(units: list[str]) -> list[str]:
    return [one.rpartition("/")[2] for one in units]


def test_a_page_opens_in_the_blank_rows_over_and_under_each_question():
    sheet = Sheet()
    sheet.add("p1", "paragraph", (0.1, 0.1, 0.9, 0.14))
    sheet.add("q1", "question", (0.1, 0.2, 0.4, 0.22))
    sheet.add("q2", "question", (0.6, 0.2, 0.9, 0.22))
    sheet.add("q3", "question", (0.1, 0.3, 0.4, 0.32))

    first, second = sheet.lay_out()["rows"]

    assert (keys(first["units"]), keys(second["units"])) == (["q1", "q2"], ["q3"])
    assert not first["stacked"]
    assert first["above"] == pytest.approx([0.14, 0.2], abs=0.002)
    assert first["below"] == pytest.approx([0.22, 0.3], abs=0.002) == second["above"]
    for row in (first, second):
        assert not sheet.inked(row["above"]) and not sheet.inked(row["below"])


def test_the_side_of_a_frame_crosses_an_opening_and_is_named():
    sheet = Sheet()
    sheet.fill((0.95, 0.05, 0.953, 0.6))
    sheet.add("ex1", "example", (0.1, 0.1, 0.9, 0.14))

    (row,) = sheet.lay_out()["rows"]

    assert row["frame"] == pytest.approx(0.95, abs=0.002)
    assert row["below"][0] == pytest.approx(0.14, abs=0.002)


def test_an_example_opens_by_its_parts_and_a_rule_worked_out_does_not_open():
    sheet = Sheet()
    sheet.add("demo1", "example", (0.1, 0.05, 0.9, 0.08))
    sheet.add("ex1", "example", (0.1, 0.1, 0.9, 0.4), ink=False)
    sheet.fill((0.5, 0.1, 0.9, 0.12))
    sheet.add("ex1.q1", "question", (0.1, 0.2, 0.9, 0.23), parent="ex1")
    sheet.add("ex1.q2", "question", (0.1, 0.35, 0.9, 0.38), parent="ex1")

    layout = sheet.lay_out()

    assert [keys(row["units"]) for row in layout["rows"]] == [["ex1.q1"], ["ex1.q2"]]
    # The words over the parts are a piece of their own.
    assert [part["unit"] and keys([part["unit"]])[0] for part in layout["parts"]] == [None, None, "ex1.q1", "ex1.q2"]
    assert layout["parts"][1]["box"] == pytest.approx([0.494, 0.0957, 0.906, 0.1243], abs=0.002)


def test_lines_in_a_coloured_box_open_through_its_colour():
    sheet = Sheet()
    sheet.fill((0.05, 0.05, 0.95, 0.9), (250, 245, 215))
    for index in range(4):
        sheet.add(f"q{index + 1}", "question", (0.2, 0.1 + 0.2 * index, 0.8, 0.12 + 0.2 * index))

    rows = sheet.lay_out()["rows"]

    assert [keys(row["units"]) for row in rows] == [["q1"], ["q2"], ["q3"], ["q4"]]
    assert rows[1]["above"] == pytest.approx([0.12, 0.3], abs=0.003)


def test_a_note_beside_the_questions_stays_whole_and_only_their_column_opens():
    sheet = Sheet()
    sheet.add("n1", "paragraph", (0.72, 0.1, 0.92, 0.7))
    for index in range(3):
        sheet.add(f"q{index + 1}", "question", (0.1, 0.12 + 0.2 * index, 0.6, 0.15 + 0.2 * index))

    (split,) = sheet.lay_out()["rows"]

    note, questions = split["columns"]
    assert note["rows"] == [] and note["left"] == questions["right"]
    assert 0.6 < note["left"] < 0.72
    assert [keys(row["units"]) for row in questions["rows"]] == [["q1"], ["q2"], ["q3"]]
    assert questions["rows"][1]["above"] == pytest.approx([0.15, 0.32], abs=0.003)
    for row in questions["rows"]:
        assert not sheet.inked(row["above"], (0, note["left"])) and not sheet.inked(row["below"], (0, note["left"]))


def test_questions_one_over_the_other_with_no_blank_row_share_an_opening():
    sheet = Sheet()
    sheet.add("q1", "question", (0.1, 0.2, 0.9, 0.23))
    sheet.add("q2", "question", (0.1, 0.23, 0.9, 0.26))

    (row,) = sheet.lay_out()["rows"]

    assert row["stacked"] and keys(row["units"]) == ["q1", "q2"]


def test_a_figure_opens_under_itself_and_is_read_before_the_words_beside_it():
    sheet = Sheet()
    sheet.add("q1", "question", (0.5, 0.2, 0.9, 0.3), text="سؤال")
    sheet.add("f1", "figure", (0.1, 0.2, 0.4, 0.4))
    sheet.add("f1.a", "figure_part", (0.2, 0.25, 0.25, 0.3), parent="f1")
    sheet.add("f2", "figure", (0.1, 0.6, 0.4, 0.7))

    layout = sheet.lay_out()

    (figure,) = layout["figures"]
    assert figure["id"] == "B/p001/f1" and 0.4 < figure["cut"] < 0.6
    assert [part["side"] for part in layout["parts"]] == ["middle", "right", "middle"]


def contents_sheet(*lines: list[str]) -> Sheet:
    sheet = Sheet()
    sheet.add("h1", "heading", (0.4, 0.05, 0.6, 0.08), text="قائمة المحتويات")
    cells = [
        {"row": row, "column": column, "text": text} for row, words in enumerate(lines) for column, text in enumerate(words)
    ]
    sheet.add("t1", "table", (0.1, 0.2, 0.9, 0.2 + 0.05 * len(lines) - 0.03), ink=False, cells=cells)
    for row in range(len(lines)):
        top = 0.2 + 0.05 * row
        sheet.fill((0.1, top, 0.13, top + 0.02))
        for dot in range(20):
            sheet.fill((0.15 + 0.02 * dot, top + 0.017, 0.153 + 0.02 * dot, top + 0.02))
        sheet.fill((0.6, top, 0.9, top + 0.02))

    return sheet


def test_the_lines_of_a_contents_page():
    sheet = contents_sheet(["الوحدة 1", "الأعداد", "6"], ["الدرس 1 الجمع", "8"], ["اختبار نهاية الوحدة", "31"])

    unit, lesson, test = sheet.lay_out()["contents"]

    assert [(one["kind"], one["label"], one["title"], one["printed_page_number"]) for one in (unit, lesson, test)] == [
        ("unit", "الوحدة 1", "الأعداد", "6"),
        ("lesson", "الدرس 1", "الجمع", "8"),
        ("part", None, "اختبار نهاية الوحدة", "31"),
    ]
    assert lesson["words"] == pytest.approx([0.6, 0.25, 0.9, 0.27], abs=0.002)
    assert lesson["number"] == pytest.approx([0.1, 0.13], abs=0.002)


def test_a_printed_head_over_the_lines_is_none_of_them():
    sheet = contents_sheet(["الموضوعُ", "الصفحةُ"], ["الوَحدةُ الأولى: الطاقة", "7"], ["الدرسُ الأول: الشغل", "10"])

    lines = sheet.lay_out()["contents"]

    assert [(one["kind"], one["title"], one["printed_page_number"]) for one in lines] == [
        ("unit", "الطاقة", "7"),
        ("lesson", "الشغل", "10"),
    ]
    assert lines[0]["words"] == pytest.approx([0.6, 0.25, 0.9, 0.27], abs=0.002)


def test_a_table_of_anything_else_is_no_contents_page():
    assert contents_sheet(["السرعة", "8"], ["الزمن", "ثانيتان"]).lay_out()["contents"] == []


def test_a_page_with_nothing_to_work_on():
    sheet = Sheet()
    sheet.add("p1", "paragraph", (0.1, 0.1, 0.9, 0.14))

    layout = sheet.lay_out()

    assert layout["rows"] == [] and len(layout["parts"]) == 1 and layout["figures"] == [] and layout["contents"] == []
