import pytest
from pydantic import ValidationError

from src.modules.s06_content_prep.annotation import AnnotationError, compile_annotation
from src.modules.s06_content_prep.checks import check_arabic, check_maths, coverage
from src.modules.s06_content_prep.maths_value import MathsSyntaxError, check_chain, parse_maths, same_value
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


def test_a_wrong_step_in_a_solution_is_found() -> None:
    pytest.importorskip("sympy")
    steps = [("a", r"f(x)=\cos 2x"), ("b", r"f'(x)=-\sin 2x\times 2"), ("c", r"=-2\sin 2x")]
    assert check_chain(steps).failed == []
    assert check_chain([*steps[:2], ("c", r"=-3\sin 2x")]).failed == ["c"]
    assert check_chain([steps[0], ("b", r"f'(x)=\sin 2x")]).failed == ["b"]
