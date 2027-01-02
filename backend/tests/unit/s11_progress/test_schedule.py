"""The rule of the automatic plan, on made-up lines of sessions. No clock and no database."""

from datetime import date, timedelta

import pytest

from src.modules.s11_progress.planner.constants import BREAK_MINUTES, Reason
from src.modules.s11_progress.planner.schedule import Line, Placed, Session, Time, build, last_day_of, share, weekday

SUNDAY = date(2027, 1, 10)
EVERY_DAY = {day: [(16 * 60, 19 * 60)] for day in range(7)}


def sessions(book: str, count: int) -> list[Session]:
    return [Session(book, page, page, page, True) for page in range(1, count + 1)]


def time(**more) -> Time:
    return Time(**{"today": SUNDAY, "minute": 0, "free": EVERY_DAY, "limit": 120, "session": 45, **more})


def hours(placed: list[Placed]) -> list[tuple[int, int]]:
    return [((one.day - SUNDAY).days, one.start_minute) for one in placed]


def of(placed: list[Placed], subject: str) -> list[int]:
    return [one.session.page for one in placed if one.subject == subject]


def test_the_same_inputs_give_the_same_plan():
    lines = [Line("a", sessions("A", 9), [SUNDAY + timedelta(days=4)]), Line("b", sessions("B", 7))]
    assert build(lines, time()) == build(lines, time())


def test_each_subject_in_the_order_of_its_book_and_the_subjects_in_turn():
    placed = build([Line("a", sessions("A", 4)), Line("b", sessions("B", 2))], time())

    assert [one.subject for one in placed] == ["a", "b", "a", "b", "a", "a"]
    assert of(placed, "a") == [1, 2, 3, 4]
    assert of(placed, "b") == [1, 2]
    assert {one.reason for one in placed} == {Reason.NEXT_IN_BOOK}


def test_sessions_stand_in_the_free_hours_with_a_break_and_under_the_limit():
    placed = build([Line("a", sessions("A", 5))], time())

    # 120 minutes hold two sessions of 45, and the free hours would hold three.
    first, second = 16 * 60, 16 * 60 + 45 + BREAK_MINUTES
    assert hours(placed) == [(0, first), (0, second), (1, first), (1, second), (2, first)]


def test_an_hour_the_student_did_not_call_free_is_not_used():
    placed = build([Line("a", sessions("A", 3))], time(free={2: [(600, 700)], 5: [(600, 660)]}))

    assert hours(placed) == [(2, 600), (5, 600), (9, 600)]
    assert build([Line("a", sessions("A", 3))], time(free={})) == []


def test_two_free_times_that_touch_have_the_break_between_their_sessions():
    placed = build([Line("a", sessions("A", 2))], time(free={0: [(600, 645), (645, 720)]}))

    assert hours(placed) == [(0, 600), (0, 660)]


def test_protected_and_taken_hours_are_left_alone():
    protected = {0: [(16 * 60, 17 * 60 + 5)]}
    taken = {SUNDAY + timedelta(days=1): [(16 * 60 + 30, 17 * 60)]}
    placed = build([Line("a", sessions("A", 4))], time(protected_weekly=protected, taken=taken))

    # After 17:05 comes the next quarter. The next day the hour before half past is too short.
    assert hours(placed) == [(0, 17 * 60 + 15), (0, 18 * 60 + 15), (1, 17 * 60), (1, 18 * 60)]


def test_a_day_that_is_full_of_the_students_own_tasks_gets_no_more():
    placed = build([Line("a", sessions("A", 1))], time(planned={SUNDAY: 80}))
    assert hours(placed) == [(1, 16 * 60)]


def test_today_begins_now_and_never_before():
    placed = build([Line("a", sessions("A", 2))], time(minute=17 * 60 + 20))
    assert hours(placed) == [(0, 17 * 60 + 30), (1, 16 * 60)]


def test_a_near_exam_goes_first_and_leaves_room_for_the_others():
    exam = SUNDAY + timedelta(days=2)
    placed = build(
        [Line("a", sessions("A", 12)), Line("b", sessions("B", 12), [exam])],
        time(limit=180, free={d: [(900, 1200)] for d in range(7)}),
    )
    days = {day: [one.subject for one in placed if one.day == SUNDAY + timedelta(days=day)] for day in range(3)}

    assert days[0] == ["b", "b", "a", "a"]
    assert days[1] == ["b", "b", "a", "a"]
    # On the day of the exam nothing is urgent any more, and the turns even out.
    assert days[2][0] == "a"
    assert [one.reason for one in placed[:3]] == [Reason.EXAM_NEAR, Reason.EXAM_NEAR, Reason.NEXT_IN_BOOK]


def test_a_near_exam_takes_the_whole_day_when_nothing_else_waits():
    placed = build([Line("a", sessions("A", 3), [SUNDAY + timedelta(days=1)])], time(limit=180))
    assert hours(placed)[:3] == [(0, 960), (0, 1020), (0, 1080)]


def test_an_exam_further_than_a_week_changes_nothing_yet():
    far = [Line("a", sessions("A", 3)), Line("b", sessions("B", 3), [SUNDAY + timedelta(days=30)])]
    assert [one.subject for one in build(far, time())] == ["a", "b"] * 3


def test_it_goes_on_over_the_end_of_a_month_and_a_year():
    thursday = date(2026, 12, 31)
    placed = build([Line("a", sessions("A", 4))], time(today=thursday, limit=45))

    assert [one.day for one in placed] == [thursday, date(2027, 1, 1), date(2027, 1, 2), date(2027, 1, 3)]


def test_the_week_begins_on_sunday_and_a_plan_reaches_the_saturday_after_next():
    assert [weekday(SUNDAY + timedelta(days=day)) for day in range(7)] == list(range(7))
    saturday = date(2027, 1, 23)
    # Friday and Saturday are the last two days of the week they are in.
    assert {last_day_of(SUNDAY + timedelta(days=day)) for day in range(7)} == {saturday}
    assert last_day_of(SUNDAY + timedelta(days=7)) == saturday + timedelta(days=7)
    assert last_day_of(date(2026, 12, 31)) == date(2027, 1, 9)


@pytest.mark.parametrize(
    ("pages", "minutes", "expected"),
    [
        ([], 10, []),
        ([4], 90, [(4, 4)]),
        ([1, 2, 3, 4], 10, [(1, 4)]),
        (list(range(8, 21)), 10, [(8, 11), (12, 15), (16, 20)]),
        # A page that is not prepared is never where a session opens.
        ([1, 2, 5, 6, 7, 9], 15, [(1, 5), (6, 9)]),
    ],
)
def test_a_lesson_is_shared_out_over_whole_pages(pages: list[int], minutes: int, expected: list[tuple[int, int]]):
    assert share(pages, minutes, 45) == expected
