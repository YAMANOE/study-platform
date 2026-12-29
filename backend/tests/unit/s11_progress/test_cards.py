"""The rules of D141 and the empty place of D142, on made-up answers and without a database."""

import itertools
import uuid
from datetime import UTC, datetime, timedelta

from src.modules.s11_progress.mastery import METHOD, Category, Try, categorise
from src.modules.s11_progress.mistakes import cards_of
from src.modules.s11_progress.models import CardWork, Evidence, ExamRecord

STUDENT = uuid.UUID(int=1)
START = datetime(2026, 12, 1, tzinfo=UTC)


def exam(day: int, *answers: tuple[str, str | None, str | None], subject: str = "الرياضيات") -> list:
    """Answers as (outcome, idea, cause), each to a question of its own unless ``same`` says otherwise."""
    attempt = uuid.UUID(int=100 + day)
    record = ExamRecord(
        attempt_id=attempt,
        version=1,
        student_id=STUDENT,
        exam_id=f"E{day}",
        title="",
        subject=subject,
        grade=11,
        kind="unit",
        scope="",
        lesson_book_id=None,
        lesson_first_page=None,
        submitted_at=START + timedelta(days=day),
        score=0,
        total_marks=0,
    )
    return [
        (
            Evidence(
                attempt_id=attempt,
                question_id=f"q{number}",
                position=number,
                outcome=outcome,
                idea=idea,
                content_hash=f"{day}/{number}",
                spent_ms=0,
                cause=cause,
            ),
            record,
        )
        for number, (outcome, idea, cause) in enumerate(answers, start=1)
    ]


def states(answers: list, work: dict | None = None) -> list[tuple[int, bool]]:
    """How often each mistake happened, and whether its card is in «راجعتها»."""
    return [(len(card.wrong), card.reviewed_at is not None) for card in cards_of(STUDENT, answers, work or {})]


WRONG, RIGHT, BLANK = ("wrong", "الميل", None), ("correct", "الميل", None), ("blank", "الميل", None)


def test_a_wrong_answer_is_a_card_and_a_blank_or_right_one_is_not():
    assert states(exam(1, WRONG, BLANK, RIGHT)) == [(1, False)]


def test_only_a_later_new_question_on_the_same_idea_moves_the_card():
    wrong = exam(1, WRONG)
    assert states(wrong + exam(2, RIGHT)) == [(1, True)]
    assert states(wrong + exam(2, ("correct", "المشتقة", None))) == [(1, False)]
    assert states(wrong + exam(2, RIGHT, subject="الفيزياء")) == [(1, False)]
    assert states(exam(3, WRONG) + exam(2, RIGHT)) == [(1, False)]
    # In the same paper it is no later review.
    assert states(exam(1, WRONG, RIGHT)) == [(1, False)]


def test_the_same_question_again_is_no_new_application():
    again = exam(2, RIGHT)
    again[0][0].content_hash = "1/1"
    assert states(exam(1, WRONG) + again) == [(1, False)]


def test_without_an_idea_nothing_is_guessed():
    assert states(exam(1, ("wrong", None, None)) + exam(2, ("correct", None, None))) == [(1, False)]


def test_two_mistakes_on_one_idea_are_one_card_only_when_their_cause_is_proven():
    assert states(exam(1, WRONG, WRONG)) == [(1, False), (1, False)]
    sign, rule = ("wrong", "الميل", "sign"), ("wrong", "الميل", "rule")
    assert sorted(states(exam(1, sign, rule) + exam(2, sign))) == [(1, False), (2, False)]


def test_the_mistake_again_brings_its_card_back():
    sign = ("wrong", "الميل", "sign")
    assert states(exam(1, sign) + exam(2, RIGHT)) == [(1, True)]
    assert states(exam(1, sign) + exam(2, RIGHT) + exam(3, sign)) == [(2, False)]


def test_a_card_taken_back_waits_for_another_success():
    answers = exam(1, WRONG) + exam(2, RIGHT)
    card = cards_of(STUDENT, answers, {})[0].id
    work = {card: CardWork(student_id=STUDENT, card_id=card, restored_at=START + timedelta(days=3))}
    assert states(answers, work) == [(1, False)]
    assert states(answers + exam(4, RIGHT), work) == [(1, True)]


def test_the_order_answers_arrive_in_changes_no_card():
    parts = [exam(1, ("wrong", "الميل", "sign")), exam(2, RIGHT), exam(3, ("wrong", "الميل", "sign"), WRONG), exam(4, RIGHT)]
    seen = {
        tuple((card.id, len(card.wrong), card.reviewed_at) for card in cards_of(STUDENT, sum(order, []), {}))
        for order in itertools.permutations(parts)
    }
    assert len(seen) == 1


def test_no_method_is_chosen_and_then_nothing_is_called_mastered():
    tried = Try(START, "a", correct=True, independent=True)
    assert METHOD is None
    assert categorise([tried] * 50, None) is None
    assert categorise([], None) is Category.UNTRIED


def test_a_chosen_method_gets_the_history_oldest_first():
    class Last:
        name = "last"

        def category(self, history):
            return Category.INDEPENDENT if history[-1].correct else Category.NEEDS_REVIEW

    old, new = Try(START, "a", False, True), Try(START + timedelta(days=1), "b", True, True)
    assert categorise([new, old], Last()) is Category.INDEPENDENT
