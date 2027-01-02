"""The rule of the automatic plan. Pure: no clock, no database, no chance, so the same inputs give the same plan.

The documents say what a plan respects (D143, D144, D145) and leave the rule open, so this is the simplest one that does:

1. Every subject is a line of sessions in the order of its book. The workbook's lesson follows the same lesson of the
   student's book.
2. Days are filled from now on, each hour the student called free, from the earliest. Nothing is put on a protected time or
   on a task that stays, nor over the day's limit, and a break stands between two sessions.
3. The next session goes to the subject that has had the fewest so far. One whose exam is near goes first.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from .constants import BREAK_MINUTES, EXAM_IS_NEAR, LOOK_AHEAD, QUARTER, SESSIONS_OF_A_NEAR_EXAM, Reason

Span = tuple[int, int]


@dataclass(frozen=True)
class Session:
    book_id: str
    lesson_first_page: int
    page: int
    last_page: int
    ends_lesson: bool


@dataclass(frozen=True)
class Line:
    """What is left of one subject."""

    subject: str
    sessions: Sequence[Session]
    exams: Sequence[date] = ()


@dataclass(frozen=True)
class Placed:
    day: date
    start_minute: int
    subject: str
    session: Session
    reason: Reason


@dataclass(frozen=True)
class Time:
    """What the student's days allow."""

    today: date
    minute: int
    free: Mapping[int, Sequence[Span]]
    """By day of the week, 0 for Sunday."""
    limit: int
    session: int
    taken: Mapping[date, Sequence[Span]] = field(default_factory=dict)
    protected_weekly: Mapping[int, Sequence[Span]] = field(default_factory=dict)
    planned: Mapping[date, int] = field(default_factory=dict)
    """Minutes of the day's limit that tasks which stay already use."""


def weekday(day: date) -> int:
    return day.isoweekday() % 7


def last_day_of(today: date) -> date:
    """Saturday of the week after this one: a plan always has one whole week ahead of it, whatever day it is made on."""
    return today + timedelta(days=13 - weekday(today))


def share(pages: Sequence[int], minutes_of_a_page: int, session: int) -> list[Span]:
    """Cut the pages of a lesson into sessions, as evenly as whole pages go."""
    if not pages:
        return []
    count = min(len(pages), max(1, -(-len(pages) * minutes_of_a_page // session)))

    return [(pages[index * len(pages) // count], pages[(index + 1) * len(pages) // count - 1]) for index in range(count)]


def _quarter(minute: int) -> int:
    return -(-minute // QUARTER) * QUARTER


def _hours(day: date, time: Time) -> list[int]:
    """Where sessions can start on a day."""
    busy = sorted([*time.taken.get(day, ()), *time.protected_weekly.get(weekday(day), ())])
    left = time.limit - time.planned.get(day, 0)
    cursor = _quarter(time.minute) if day == time.today else 0
    starts = []
    for start, end in sorted(time.free.get(weekday(day), ())):
        cursor = max(cursor, _quarter(start))
        while left >= time.session and cursor + time.session <= end:
            blocked = next((until for since, until in busy if since < cursor + time.session and cursor < until), None)
            if blocked is not None:
                cursor = _quarter(blocked)
                continue
            starts.append(cursor)
            cursor += time.session + BREAK_MINUTES
            left -= time.session

    return starts


def build(lines: Sequence[Line], time: Time) -> list[Placed]:
    """Every session of every subject on its day, until none is left or a year is full."""
    placed: list[Placed] = []
    reached = [0] * len(lines)

    for ahead in range(LOOK_AHEAD):
        day = time.today + timedelta(days=ahead)
        today: Counter[int] = Counter()
        for start in _hours(day, time):
            waiting = [index for index, line in enumerate(lines) if reached[index] < len(line.sessions)]
            if not waiting:
                return placed
            chosen, reason = _next(lines, waiting, reached, today, day)
            line = lines[chosen]
            placed.append(Placed(day, start, line.subject, line.sessions[reached[chosen]], reason))
            reached[chosen] += 1
            today[chosen] += 1

    return placed


def _next(
    lines: Sequence[Line], waiting: Sequence[int], reached: Sequence[int], today: Counter[int], day: date
) -> tuple[int, Reason]:
    def days_to_exam(index: int) -> int | None:
        return min((left for exam in lines[index].exams if 0 < (left := (exam - day).days) <= EXAM_IS_NEAR), default=None)

    near = sorted((left, index) for index in waiting if (left := days_to_exam(index)) is not None)
    for _, index in near:
        if today[index] < SESSIONS_OF_A_NEAR_EXAM or len(waiting) == 1:
            return index, Reason.EXAM_NEAR

    return min(waiting, key=lambda index: (today[index] if near else 0, reached[index], index)), Reason.NEXT_IN_BOOK
