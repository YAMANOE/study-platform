"""When an idea is mastered, when that is lost and when it is asked again (D140, D142, D286)."""

from datetime import date, datetime, timedelta

import pytest

from src.modules.s11_progress import mastery
from src.modules.s11_progress.mastery import METHOD, Category, InARow, Try, categorise, method_for
from src.modules.s11_progress.planner.constants import JORDAN

NOON = datetime(2027, 1, 1, 12, tzinfo=JORDAN)


def right(day: int, question: str) -> Try:
    return Try(NOON + timedelta(days=day), question, correct=True, independent=True)


def wrong(day: int, question: str) -> Try:
    return Try(NOON + timedelta(days=day), question, correct=False, independent=True)


def helped(day: int, question: str) -> Try:
    return Try(NOON + timedelta(days=day), question, correct=True, independent=False)


MASTERED = [right(0, "a"), right(0, "b"), right(3, "c")]


@pytest.mark.parametrize(
    ("history", "category"),
    [
        ([right(0, "a")], Category.NEEDS_REVIEW),
        ([helped(0, "a")], Category.ASSISTED),
        ([helped(day, str(day)) for day in range(0, 90, 7)], Category.ASSISTED),
        (MASTERED, Category.INDEPENDENT),
        ([right(0, "a"), right(0, "b"), right(0, "c")], Category.NEEDS_REVIEW),
        ([right(0, "a"), right(7, "a"), right(20, "a")], Category.NEEDS_REVIEW),
        ([right(0, "a"), right(0, "b"), wrong(3, "c"), right(3, "d")], Category.NEEDS_REVIEW),
        ([right(0, "a"), helped(1, "b"), right(2, "c"), right(3, "d")], Category.INDEPENDENT),
        ([*MASTERED, wrong(14, "d")], Category.INDEPENDENT),
        ([*MASTERED, wrong(14, "d"), right(16, "e"), wrong(20, "f")], Category.INDEPENDENT),
        ([*MASTERED, wrong(14, "d"), wrong(16, "e")], Category.NEEDS_REVIEW),
        ([*MASTERED, wrong(14, "d"), wrong(16, "d")], Category.INDEPENDENT),
        ([*MASTERED, helped(14, "d")], Category.INDEPENDENT),
    ],
)
def test_what_an_idea_is_called(history: list[Try], category: Category):
    assert categorise(history, METHOD) is category
    assert categorise(history[::-1], METHOD) is category


@pytest.mark.parametrize(
    ("more", "days"),
    [
        ([], 3 + 7),
        ([right(10, "d")], 10 + 21),
        ([right(10, "d"), right(31, "e")], 31 + 60),
        ([right(10, "d"), right(31, "e"), right(91, "f")], 91 + 60),
        ([right(3, "d")], 3 + 7),
        ([wrong(14, "d")], 14 + 2),
    ],
)
def test_reviews_move_apart_and_a_mistake_asks_for_a_short_check(more: list[Try], days: int):
    assert METHOD.stand([*MASTERED, *more]).due == date(2027, 1, 1) + timedelta(days)


def test_a_day_is_one_of_jordan():
    """22:30 in UTC on one day and 20:30 on the next are the same day in Amman."""
    late = datetime.fromisoformat("2027-01-01T22:30:00Z")
    same_day = [Try(late + timedelta(hours=hours), str(hours), correct=True, independent=True) for hours in (0, 11, 22)]

    assert categorise(same_day, METHOD) is Category.NEEDS_REVIEW


def test_a_subject_can_have_numbers_of_its_own(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(mastery, "REVIEWS_ARE_PLANNED", True)
    monkeypatch.setitem(mastery.METHOD_OF_SUBJECT, "التاريخ", InARow(name="history", right=2))
    two = [right(0, "a"), right(1, "b")]

    assert categorise(two, method_for("التاريخ", idea_is_registered=True, questions=8)) is Category.INDEPENDENT
    assert categorise(two, method_for("الرياضيات", idea_is_registered=True, questions=8)) is Category.NEEDS_REVIEW


def test_nothing_is_judged_before_all_three_conditions_hold(monkeypatch: pytest.MonkeyPatch):
    """When this fails because reviews were switched on: «خطتي» must read ``Standing.due`` in the same commit (D286)."""
    assert method_for("الرياضيات", idea_is_registered=True, questions=8) is None
    monkeypatch.setattr(mastery, "REVIEWS_ARE_PLANNED", True)
    assert method_for("الرياضيات", idea_is_registered=False, questions=8) is None
    assert method_for("الرياضيات", idea_is_registered=True, questions=7) is None
    assert method_for("الرياضيات", idea_is_registered=True, questions=8) is METHOD
    monkeypatch.setitem(mastery.METHOD_OF_SUBJECT, "التاريخ", InARow(questions_needed=12))
    assert method_for("التاريخ", idea_is_registered=True, questions=8) is None

    assert categorise(MASTERED, None) is None
    assert categorise([], None) is Category.UNTRIED
