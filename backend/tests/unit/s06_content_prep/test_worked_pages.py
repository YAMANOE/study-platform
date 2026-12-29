import pytest

from src.modules.s06_content_prep.worked_pages import (
    check_intersections,
    check_solutions,
    check_value_tables,
    functions_of,
    solutions,
)
from src.modules.s06_content_prep.worked_solution import Verdict

from .record_fixture import element, record

pytest.importorskip("sympy")


def test_a_solution_that_goes_on_overleaf_is_one_solution() -> None:
    one = record(
        1,
        [
            element(1, "ex1", "example", 0, text="$x^2+y^2=8$", printed_label="مثال 1"),
            element(1, "ex1.s1", "solution_step", 1, text=r"$2x+2y\frac{dy}{dx}=0$", step_number=1),
        ],
        continues=("ex1",),
    )
    two = record(
        2,
        [
            element(2, "ex1", "example", 0),
            element(2, "ex1.s2", "solution_step", 1, text=r"$\frac{dy}{dx}=-\frac{x}{y}$", step_number=2),
            element(2, "ex1.s3", "solution_step", 2, text=r"$\frac{dy}{dx}=\frac{x}{y}$", step_number=3),
        ],
    )
    (worked,) = solutions([two, one])
    assert len(worked.steps) == 3
    verdicts = {k.rpartition("/")[2]: r.verdict for k, r in check_solutions([worked]).items()}
    assert verdicts == {"ex1.s1": Verdict.HOLDS, "ex1.s2": Verdict.HOLDS, "ex1.s3": Verdict.FAILS}


def test_a_solution_the_book_calls_wrong_is_not_an_error_of_the_record() -> None:
    page = record(
        1,
        [
            element(1, "ex1", "example", 0, text=r"$\sqrt{-4}\times\sqrt{-9}$", shown_as_wrong=True),
            element(1, "ex1.s1", "solution_step", 1, text=r"$\sqrt{-4}\times\sqrt{-9}=6$", step_number=1, shown_as_wrong=True),
        ],
    )
    (result,) = check_solutions(solutions([page])).values()
    assert (result.verdict, result.reason) == (Verdict.UNCHECKED, "the book prints it as a wrong answer")


def _table(rows: list[list[str]]) -> dict[str, object]:
    cells = [{"row": r, "column": c, "text": t} for r, row in enumerate(rows) for c, t in enumerate(row)]
    return element(1, "t1", "table", 1, direction="ltr", cells=cells)


def test_a_table_of_values_is_computed_from_its_heading_or_from_the_function_of_the_page() -> None:
    given = element(1, "p1", "paragraph", 0, text="$f(x)=x^2-1$")
    page = record(1, [given, _table([["$x$", "$-2$", "$0$", "$3$"], ["$f(x)$", "$3$", "$1$", "$8$"]])])
    results = check_value_tables(page, functions_of(page))
    assert [r.verdict for r in results] == [Verdict.HOLDS, Verdict.FAILS, Verdict.HOLDS]
    absolute = record(1, [given, _table([["$x$", "$-2$"], ["$y=|x|$", "$2$"]])])
    assert [r.verdict for r in check_value_tables(absolute, {})] == [Verdict.HOLDS]


@pytest.mark.parametrize(("height", "verdict"), [("-1", Verdict.HOLDS), ("1", Verdict.FAILS)])
def test_a_note_on_where_two_graphs_meet_is_computed(height: str, verdict: Verdict) -> None:
    text = rf"تقاطع منحنيي المعادلتين: $y=\cos x$، و $y={height}$ عندما $x=\pi$"
    page = record(1, [element(1, "n1", "paragraph", 0, text=text)])
    assert [r.verdict for r in check_intersections(page)] == [verdict]
