"""The clock of an attempt, against the cases of D130 and D160. All in minutes from the start."""

from datetime import UTC, datetime, timedelta

import pytest

from src.modules.s09_exams.clock import Clock, read_clock

START = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    return START + timedelta(minutes=minutes)


def clock(
    now: float, outages=(), faults=(), *, duration: float = 60, allowance: float = 5
) -> tuple[float, float, float | None]:
    """Minutes left, allowance left, and when it ended."""
    read: Clock = read_clock(
        started_at=START,
        duration=timedelta(minutes=duration),
        allowance=timedelta(minutes=allowance),
        outages=[(at(a), at(b)) for a, b in outages],
        faults=[(at(a), at(b)) for a, b in faults],
        now=at(now),
    )
    ended = None if read.ended_at is None else (read.ended_at - START) / timedelta(minutes=1)

    return read.remaining / timedelta(minutes=1), read.allowance_left / timedelta(minutes=1), ended


def test_it_runs_from_the_start():
    assert clock(0) == (60, 5, None)
    assert clock(10) == (50, 5, None)
    assert clock(59.99)[2] is None
    assert clock(60) == (0, 5, 60)
    assert clock(500) == (0, 5, 60)


def test_the_worked_example_of_d130():
    """Two minutes, then four: it stops for two and for three, and one minute is spent."""
    first, second = (10, 12), (20, 24)

    assert clock(12, [first]) == (50, 3, None)
    assert clock(20, [first]) == (42, 3, None)
    assert clock(24, [first, second]) == (41, 0, None)
    # 24 minutes passed, 18 of them connected, and one of the six was counted.
    assert clock(65, [first, second]) == (0, 0, 65)


def test_the_allowance_does_not_come_back():
    assert clock(30, [(1, 6), (10, 20)]) == (60 - 25, 0, None)


def test_a_counted_school_exam_has_none():
    assert clock(24, [(10, 12), (20, 24)], allowance=0) == (36, 0, None)
    assert clock(70, [(55, 70)], allowance=0) == (0, 0, 60)


def test_time_that_ends_while_offline():
    assert clock(64.9, [(58, 64.9)])[2] is None
    assert clock(70, [(58, 70)]) == (0, 0, 65)
    # With three minutes left of the allowance it ends three minutes later.
    assert clock(100, [(10, 12), (58, 100)]) == (0, 0, 65)


def test_a_fault_is_made_good_in_full_and_costs_no_allowance():
    assert clock(30, faults=[(10, 25)]) == (45, 5, None)
    assert clock(30, faults=[(10, 25)], allowance=0) == (45, 0, None)
    # The student heard nothing for the whole of it, and for two minutes more.
    assert clock(30, [(10, 27)], [(10, 25)]) == (45 + 2, 3, None)
    # Two reports of one fault, one inside the other.
    assert clock(30, faults=[(10, 25), (12, 20)]) == (45, 5, None)


def test_a_fault_before_the_start_or_after_the_end_changes_nothing():
    assert clock(10, faults=[(-30, -5)]) == (50, 5, None)
    assert clock(10, faults=[(-30, 4)]) == (54, 5, None)
    assert clock(90, faults=[(70, 80)]) == (0, 5, 60)


@pytest.mark.parametrize("second", [0, 1, 299, 300, 301])
def test_the_allowance_ends_to_the_second(second: int):
    left, allowance, _ = clock(10 + second / 60, [(10, 10 + second / 60)])

    assert left * 60 == pytest.approx(50 * 60 - max(second - 300, 0))
    assert allowance * 60 == pytest.approx(max(300 - second, 0))
