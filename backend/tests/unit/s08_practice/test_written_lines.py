"""Which strokes of a sheet are one line of writing."""

from src.modules.s08_practice.correction import written_lines
from src.modules.s08_practice.schemas import Point, Stroke


def stroke(left: float, top: float, right: float, bottom: float, **more: object) -> Stroke:
    return Stroke(tool="pen", points=[Point(x=left, y=top, p=0.5), Point(x=right, y=bottom, p=0.5)], **more)


def test_signs_beside_each_other_are_one_line_and_rows_are_several():
    rows = [stroke(0.1 * n, 0.3 * row, 0.1 * n + 0.05, 0.3 * row + 0.1) for row in (1, 0) for n in range(4)]

    lines = written_lines(rows)

    assert [round(line.box[1], 2) for line in lines if line.box] == [0, 0.3]


def test_a_fraction_is_one_line():
    over, bar, under = stroke(0.2, 0, 0.3, 0.1), stroke(0.1, 0.12, 0.4, 0.121), stroke(0.2, 0.14, 0.3, 0.24)

    assert [line.box for line in written_lines([bar, under, over])] == [(0.1, 0, 0.4, 0.24)]


def test_what_is_set_aside_or_rubbed_out_is_no_line():
    eraser = Stroke(tool="eraser", points=[Point(x=0, y=0, p=0.5)])

    assert written_lines([eraser, stroke(0, 0, 1, 1, draft=True)]) == []
