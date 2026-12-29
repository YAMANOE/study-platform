from typing import Any

from src.modules.s06_content_prep.book_checks import check_book
from src.modules.s06_content_prep.page_record import PageRecord

from .record_fixture import element, record


def _sections(name: str = "الاشتقاق", **lesson: Any) -> list[dict[str, Any]]:
    return [
        {"kind": "unit", "number": "1", "name": "الوحدة", "parent": None},
        {"kind": "lesson", "number": "2", "name": name, "parent": "1", "starts_on_page": 1, "ends_on_page": 3} | lesson,
    ]


def _questions(page: int, *numbers: str, block: str = "pr1") -> list[dict[str, Any]]:
    return [element(page, block, "practice", 0, printed_label="أتدرّب")] + [
        element(page, f"{block}.q{i}", "question", i, number=number, text="$x$") for i, number in enumerate(numbers, start=1)
    ]


def _book() -> list[PageRecord]:
    return [
        record(1, _questions(1, "1", "2"), sections=_sections(), continues=("pr1",)),
        record(2, _questions(2, "3", "4"), sections=_sections()),
        record(3, _questions(3, "5", "6", block="pr2"), sections=_sections()),
    ]


def _found(pages: list[PageRecord], count: int = 3) -> list[tuple[str, int | None]]:
    return [(f.check, f.page) for f in check_book(pages, count)]


def test_a_book_that_fits_together_has_no_findings() -> None:
    assert _found(_book()) == []


def test_missing_and_doubled_pages() -> None:
    one, two, three = _book()
    assert ("page missing", None) in _found([one, two, three], 4)
    assert {("page twice", 2), ("id twice", None)} <= set(_found([one, two, two, three]))


def test_printed_numbers_follow_the_sheets() -> None:
    one, two, three = _book()
    assert _found([one, two, record(3, _questions(3, "5"), sections=_sections(), printed="4")]) == [("printed number", 3)]


def test_one_lesson_has_one_name_and_one_range_and_no_hole() -> None:
    one, two, three = _book()
    renamed = record(2, _questions(2, "3"), sections=_sections("المشتقات"))
    assert ("section with several names", None) in _found([one, renamed, three])
    longer = record(2, _questions(2, "3"), sections=_sections(ends_on_page=9))
    assert ("section with several last pages", None) in _found([one, longer, three])
    bare = record(2, _questions(2, "3"), sections=_sections()[:1])
    assert ("section missing on a page of its range", None) in _found([one, bare, three])


def test_what_continues_is_linked_from_both_sides() -> None:
    one, two, three = _book()
    lost = record(2, _questions(2, "3", block="pr9"), sections=_sections())
    assert ("continuation not found", 1) in _found([one, lost, three])
    late = [
        element(2, "ex1", "example", 0),
        element(2, "ex1.s4", "solution_step", 1, text="$x=1$", step_number=4),
    ]
    assert ("begins in the middle, not announced", 2) in _found([one, record(2, late, sections=_sections()), three])


def test_arabic_letters_are_counted_in_their_school_order() -> None:
    one, two, _ = _book()
    assert _found([one, two, record(3, _questions(3, "أ", "ب", "جـ", "د", "هـ", block="pr3"), sections=_sections())]) == []


def test_question_numbers_have_no_gap_and_no_repeat() -> None:
    one, two, three = _book()
    for numbers in (("3", "5"), ("3", "3"), ("4",)):
        wrong = record(2, _questions(2, *numbers), sections=_sections())
        assert ("question numbering", 2) in _found([one, wrong, three]), numbers
    lettered = record(3, _questions(3, "a", "b", "d", block="pr3"), sections=_sections())
    assert _found([one, two, lettered]) == [("question numbering", 3)]
