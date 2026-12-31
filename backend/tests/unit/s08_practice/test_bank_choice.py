"""Which question of the bank comes next for a student."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from src.modules.s06_content_prep.question_content import Placed
from src.modules.s08_practice.bank_choice import Met, choose
from src.modules.s08_practice.constants import SOLVED_RECENTLY

NOW = datetime(2027, 1, 10, tzinfo=UTC)
YESTERDAY = NOW - timedelta(days=1)


def one(number: int, path: int = 0) -> Placed:
    name = f"GX-{number:03d}"
    return Placed(name, 1, f"B/p001/{name}", "B", 1, path, number, [], "skill", "level", UUID(int=0))


FIVE = [one(number) for number in range(1, 6)]


def names(chosen: list[Placed]) -> list[int]:
    return [placed.position for placed in chosen]


def met(**numbers: Met) -> dict[str, Met]:
    return {f"GX-{name[1:].zfill(3)}": how for name, how in numbers.items()}


def test_new_ones_come_in_order_then_the_unsolved_and_never_the_lately_solved():
    history = met(
        n1=Met(YESTERDAY, YESTERDAY),
        n2=Met(YESTERDAY, None),
        n3=Met(YESTERDAY - timedelta(days=1), None),
        n4=Met(NOW - SOLVED_RECENTLY, NOW - SOLVED_RECENTLY),
    )

    assert names(choose(FIVE, {}, set(), NOW, limit=9)) == [1, 2, 3, 4, 5]
    assert names(choose(FIVE, history, set(), NOW, limit=9)) == [5, 4, 3, 2]


def test_a_question_whose_answer_was_given_away_is_left_out():
    reveals = {("GX-002", "GX-004")}

    assert names(choose(FIVE, met(n2=Met(YESTERDAY, None)), reveals, NOW, limit=9)) == [1, 3, 5, 2]
    # Inside one round too.
    assert names(choose(FIVE, {}, reveals, NOW, limit=9)) == [1, 2, 3, 5]


def test_a_question_that_gives_an_earlier_one_away_waits_for_it():
    reveals = {("GX-004", "GX-002")}

    assert names(choose([FIVE[3]], {}, reveals, NOW, ahead=FIVE)) == []
    assert names(choose([FIVE[3]], met(n2=Met(YESTERDAY, None)), reveals, NOW, ahead=FIVE)) == [4]


def test_two_on_the_same_fact_do_not_block_each_other_and_one_is_given():
    both_ways = {("GX-001", "GX-005"), ("GX-005", "GX-001")}

    assert names(choose(FIVE, {}, both_ways, NOW, ahead=FIVE, limit=9)) == [1, 2, 3, 4]


def test_an_exam_takes_nothing_the_student_met():
    history = met(n1=Met(YESTERDAY, None), n2=Met(NOW - 2 * SOLVED_RECENTLY, None))

    assert names(choose(FIVE, history, set(), NOW, limit=9, new_only=True)) == [3, 4, 5]
