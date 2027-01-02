"""«جاهزيتي للامتحان» (D142). An idea has a category only when ``mastery.method_for`` allows one."""

import uuid
from collections import Counter

from sqlalchemy.ext.asyncio import AsyncSession

from ..s06_content_prep.ideas import questions_of, registered_among
from ..s07_quality.question_gate import usable_among
from ..s07_quality.question_rules import Use
from .mastery import Try, categorise, method_for
from .mistakes import list_mistakes
from .record import count, evidence_of
from .schemas import IdeaStanding, ReadinessBoard


async def read_board(
    db: AsyncSession, student_id: uuid.UUID, subject: str, grade: int, lesson: tuple[str, int] | None = None
) -> ReadinessBoard:
    """The ideas the student met in a subject, or in the exams of one lesson, each once however many questions asked it."""
    history: dict[str, list[Try]] = {}
    standings: dict[str, IdeaStanding] = {}
    for answer, exam in await evidence_of(db, student_id):
        if answer.idea is None or (exam.subject, exam.grade) != (subject, grade):
            continue
        if lesson is not None and (exam.lesson_book_id, exam.lesson_first_page) != lesson:
            continue
        standing = standings.setdefault(
            answer.idea, IdeaStanding(idea=answer.idea, category=None, last_tried_at=None, open_mistakes=0)
        )
        tries = history.setdefault(answer.idea, [])
        count(standing, answer.outcome)
        if answer.outcome != "blank":
            standing.last_tried_at = exam.submitted_at
            tries.append(Try(exam.submitted_at, answer.content_hash, answer.outcome == "correct", independent=True))

    cards = await list_mistakes(db, student_id, subject=subject, lesson=lesson, state="active")
    still_open = Counter(card.idea for card in cards.mistakes if card.grade == grade)
    registered = await registered_among(db, standings)
    of_idea = await questions_of(db, registered)
    usable = await usable_among(db, Use.MASTERY, {one for questions in of_idea.values() for one in questions})
    used = None
    for idea, standing in standings.items():
        method = method_for(subject, idea_is_registered=idea in registered, questions=len(usable & of_idea.get(idea, set())))
        used = used or method
        standing.category = categorise(history[idea], method)
        standing.open_mistakes = still_open[idea]

    return ReadinessBoard(
        method=used.name if used is not None else None, subject=subject, grade=grade, ideas=list(standings.values())
    )
