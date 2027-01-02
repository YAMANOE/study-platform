import json

import pytest
from pydantic import ValidationError

from src.modules.s06_content_prep.annotation import AnnotationError, compile_annotation
from src.modules.s06_content_prep.checks import (
    check_arabic,
    check_latex,
    check_maths,
    coverage,
    latex_symbols,
    unknown_commands,
)
from src.modules.s06_content_prep.maths_value import MathsSyntaxError, parse_maths, same_value
from src.modules.s06_content_prep.page_record import PageRecord, page_record_json_schema

from .raw_fixture import raw_page

NOTES = """ex1 ¦ example ¦ 0 ¦ مثال
ex1.s1 ¦ step ¦ 1 + 2 ¦ $y=2x$ ¦ reason=السبب
ex1.s2 ¦ step ¦ 3 ¦ $y=4$
f1 ¦ figure ¦ D0 ¦ ¦ kind=graph"""


def _record(notes: str = NOTES) -> PageRecord:
    return compile_annotation(notes, raw_page(), reader="test")


def _by_key(record: PageRecord) -> dict[str, object]:
    return {e.id.rpartition("/")[2]: e for e in record.elements}


def test_positions_come_from_the_pdf_and_a_parent_holds_its_children() -> None:
    elements = _by_key(_record())
    assert elements["ex1.s1"].bbox == (0.1, 0.2, 0.8, 0.22)  # type: ignore[attr-defined]
    assert elements["ex1.s1"].reason_bbox == (0.7, 0.2, 0.8, 0.22)  # type: ignore[attr-defined]
    assert elements["ex1"].bbox == (0.1, 0.1, 0.8, 0.32)  # type: ignore[attr-defined]
    assert elements["f1"].position_source == "drawing"  # type: ignore[attr-defined]


def test_a_box_judged_by_eye_is_marked_estimated() -> None:
    record = _record("p1 ¦ paragraph ¦ ~100,100,200,200 ¦ مثال")
    assert record.elements[0].position_source == "estimated"


@pytest.mark.parametrize(
    "notes",
    ["p1 ¦ paragraph ¦ ¦ مثال", "ex1.s1 ¦ step ¦ 1 ¦ $y$", "p1 ¦ unknown ¦ 1 ¦ x", "p1 ¦ paragraph ¦ W900,900,950,950 ¦ x"],
)
def test_notes_that_cannot_be_placed_are_refused(notes: str) -> None:
    with pytest.raises(AnnotationError):
        _record(notes)


def test_record_survives_json_and_refuses_unknown_fields_and_broken_references() -> None:
    record = _record()
    assert PageRecord.model_validate_json(record.model_dump_json()) == record
    data = record.model_dump(mode="json")
    with pytest.raises(ValidationError):
        PageRecord.model_validate({**data, "extra": 1})
    data["relations"][0]["source"] = "BOOK/p007/none"
    with pytest.raises(ValidationError):
        PageRecord.model_validate(data)


def test_json_schema_has_every_element_type() -> None:
    assert {"Heading", "Equation", "FigurePart", "Option", "SolutionStep"} <= set(page_record_json_schema()["$defs"])  # type: ignore[call-overload]


def test_a_changed_digit_a_changed_word_and_a_missing_line_are_seen() -> None:
    good, bad = _record(), _record(NOTES.replace("y=4", "y=5").replace("السبب", "السبت"))
    raw = raw_page()
    assert not [r for r in check_maths(good, raw) if r.missing or r.extra]
    assert [r.element_id for r in check_maths(bad, raw) if r.missing or r.extra] == ["BOOK/p007/ex1.s2"]
    assert not [r for r in check_arabic(good, raw) if r.missing_words or r.extra_words]
    assert [r for r in check_arabic(bad, raw) if r.missing_words or r.extra_words]
    assert coverage(good, raw).words == 1
    assert coverage(_record("ex1 ¦ example ¦ 0 ¦ مثال"), raw).words < 1


def test_latex_is_read_as_mathematics() -> None:
    sympy = pytest.importorskip("sympy")
    x = sympy.Symbol("x", positive=True)
    assert same_value(parse_maths(r"-4e^{\csc 4x}\csc 4x\cot 4x"), sympy.diff(sympy.exp(sympy.csc(4 * x)), x))
    assert same_value(parse_maths(r"\sin 4x\frac{d}{dx}(x^2)"), sympy.sin(4 * x) * 2 * x)
    assert same_value(parse_maths(r"\frac{\sqrt[3]{x}}{2}\times-3"), -sympy.Rational(3, 2) * sympy.cbrt(x))
    with pytest.raises(MathsSyntaxError):
        parse_maths(r"\frac{dy}{dx}")


def test_an_answer_printed_as_wrong_is_marked_with_all_of_its_parts() -> None:
    record = _record("p1 ¦ paragraph ¦ 0 ¦ خطأ ¦ wrong=yes\np1.eq1 ¦ eq ¦ 1 ¦ $y=2x$\np2 ¦ paragraph ¦ 3 ¦ $y=4$")
    assert [e.shown_as_wrong for e in record.elements] == [True, True, False]
    assert PageRecord.model_validate_json(record.model_dump_json()) == record


def test_the_mark_is_left_out_of_the_file_when_nothing_is_wrong() -> None:
    """The loader knows a page by the hash of its record: a new field may not change the records made before it."""
    record = _record()
    assert "shown_as_wrong" not in record.model_dump_json()
    assert all("shown_as_wrong" not in e for e in record.model_dump(mode="json")["elements"])
    PageRecord.model_validate(record.model_dump(mode="json"))


LINES = [(0.5, 0.1, 0.9, 0.13), (0.1, 0.14, 0.9, 0.17)]


def test_the_lines_of_an_element_are_kept_and_left_out_of_the_file_when_there_are_none() -> None:
    """The same promise as above: the records made before it keep their hash."""
    record = _record().model_dump(mode="json")
    assert all("line_boxes" not in one for one in record["elements"])

    record["elements"][0] |= {"line_boxes": LINES, "bbox": (0.1, 0.1, 0.9, 0.17)}
    again = json.loads(PageRecord.model_validate(record).model_dump_json())

    assert again["elements"][0]["line_boxes"] == [list(one) for one in LINES]
    assert again["elements"][1:] == record["elements"][1:]


@pytest.mark.parametrize(
    ("lines", "box"),
    [
        (LINES[:1], LINES[0]),
        (LINES[::-1], (0.1, 0.1, 0.9, 0.17)),
        ([LINES[0], (0.1, 0.17, 0.9, 0.14)], (0.1, 0.1, 0.9, 0.17)),
        (LINES, (0.1, 0.1, 0.9, 0.3)),
    ],
)
def test_lines_that_do_not_make_the_box_are_refused(lines: object, box: object) -> None:
    record = _record().model_dump(mode="json")
    record["elements"][0] |= {"line_boxes": lines, "bbox": box}

    with pytest.raises(ValidationError):
        PageRecord.model_validate(record)


def test_strokes_bold_vectors_and_half_arrows_print_only_what_is_under_them() -> None:
    struck = r"\cancel{y}\boldsymbol{=}\overset{\rightharpoonup}{\mathbf{4}}\overrightharpoon{}"
    record = _record(NOTES.replace("$y=4$", f"${struck}$"))
    assert not [r for r in check_maths(record, raw_page()) if r.missing or r.extra or r.unknown_commands]


def test_an_unknown_command_is_reported_and_the_rest_is_still_checked() -> None:
    record = _record(NOTES.replace("$y=4$", r"$\wobble{y}=5$").replace("$y=2x$", r"$y=\frac{2x$"))
    results = {r.element_id.rpartition("/")[2]: r for r in check_maths(record, raw_page())}
    assert results["ex1.s2"].unknown_commands == [r"\wobble"]
    assert (results["ex1.s2"].missing, results["ex1.s2"].extra) == ({"4": 1}, {"5": 1})
    assert results["ex1.s1"].problem
    problems = {p.element_id.rpartition("/")[2]: p for p in check_latex(record)}
    assert problems["ex1.s2"].unknown_commands == [r"\wobble"]
    assert problems["ex1.s1"].broken


@pytest.mark.parametrize(
    ("latex", "printed"),
    [
        (r"\psi+\gamma=\Omega", "ψ+γ=Ω"),
        (r"\operatorname{Arg}(z)", "Arg(z)"),
        (r"\begin{array}{r}x \\ y\end{array}", "xy"),
        (r"\textcolor{red}{x}\not=2", "x≠2"),
        (r"\sum_{n=1}^{4}\binom{n}{2}", "∑n=14n2"),
    ],
)
def test_school_commands_print_their_symbols(latex: str, printed: str) -> None:
    assert "".join(s for s, _ in latex_symbols(latex)) == printed
    assert not unknown_commands(latex)
