"""«دفتر أخطائي» (D141): the cards, worked out from the evidence, and what the student does to one."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s09_exams.results import read_result
from .constants import MISTAKE_NOTE_SAVED, MISTAKE_RESTORED
from .exceptions import MistakeNotFoundError
from .ledger import LEDGER
from .models import CardWork, Evidence, ExamRecord
from .record import Lessons, evidence_of
from .schemas import CardRef, CardState, LessonOption, MistakeDetail, MistakeList, MistakeRead, NoteOf, NoteWrite, Occurrence

Answered = tuple[Evidence, ExamRecord]


@dataclass(frozen=True)
class Card:
    id: uuid.UUID
    wrong: Sequence[Answered]
    """The same proven mistake each time it happened, the oldest first. One answer when its cause is unknown."""
    reviewed_at: datetime | None

    @property
    def last(self) -> Answered:
        return self.wrong[-1]


def _key(answer: Evidence, exam: ExamRecord) -> str:
    """What makes two wrong answers one card: a proven cause, and nothing less."""
    if answer.cause is not None:
        return f"cause/{exam.subject}/{exam.grade}/{answer.cause}"

    return f"answer/{answer.attempt_id}/{answer.question_id}"


def cards_of(student_id: uuid.UUID, answers: Sequence[Answered], work: Mapping[uuid.UUID, CardWork]) -> list[Card]:
    """The student's cards, the last mistake first.

    A card is in «راجعتها» once a question that is not one of its own was answered right on the same idea, alone, in an
    exam handed in after the mistake and after the student last took the card back. A solution that was looked at is no
    such thing. The mistake again is later than the success, so the card comes back by itself.
    """
    grouped: dict[uuid.UUID, list[Answered]] = {}
    ordered = sorted(answers, key=lambda one: (one[1].submitted_at, one[1].attempt_id, one[0].position))
    for answer, exam in ordered:
        if answer.outcome == "wrong":
            grouped.setdefault(uuid.uuid5(student_id, _key(answer, exam)), []).append((answer, exam))

    cards = []
    for card_id, wrong in grouped.items():
        about, where = wrong[-1]
        restored_at = work[card_id].restored_at if card_id in work else None
        since = max(where.submitted_at, restored_at) if restored_at else where.submitted_at
        own = {answer.content_hash for answer, _ in wrong}
        reviewed_at = next(
            (
                exam.submitted_at
                for answer, exam in ordered
                if about.idea is not None
                and answer.outcome == "correct"
                and (answer.idea, exam.subject, exam.grade) == (about.idea, where.subject, where.grade)
                and answer.content_hash not in own
                and exam.submitted_at > since
            ),
            None,
        )
        cards.append(Card(card_id, wrong, reviewed_at))

    return sorted(cards, key=lambda card: (card.last[1].submitted_at, -card.last[0].position), reverse=True)


async def _read(card: Card, work: Mapping[uuid.UUID, CardWork], lessons: Lessons) -> MistakeRead:
    answer, exam = card.last

    return MistakeRead(
        id=card.id,
        subject=exam.subject,
        grade=exam.grade,
        idea=answer.idea,
        cause=answer.cause,
        state="active" if card.reviewed_at is None else "reviewed",
        reviewed_at=card.reviewed_at,
        note=work[card.id].note if card.id in work else None,
        lesson=await lessons.starting_on(exam.lesson_book_id, exam.lesson_first_page),
        scope=exam.scope,
        occurrences=[
            Occurrence(
                attempt_id=exam.attempt_id,
                exam_title=exam.title,
                question_id=answer.question_id,
                question_number=answer.position,
                submitted_at=exam.submitted_at,
            )
            for answer, exam in reversed(card.wrong)
        ],
    )


async def _cards(db: AsyncSession, student_id: uuid.UUID) -> tuple[list[Card], dict[uuid.UUID, CardWork]]:
    found = await db.scalars(
        select(CardWork).where(CardWork.student_id == student_id).execution_options(populate_existing=True)
    )
    work = {row.card_id: row for row in found}

    return cards_of(student_id, await evidence_of(db, student_id), work), work


async def list_mistakes(
    db: AsyncSession,
    student_id: uuid.UUID,
    *,
    subject: str | None = None,
    unit: str | None = None,
    lesson: tuple[str, int] | None = None,
    state: CardState | None = None,
) -> MistakeList:
    """The notebook, filtered (D141). Filtering by the kind of mistake waits for proven causes."""
    cards, work = await _cards(db, student_id)
    lessons = Lessons(db)
    everything = [await _read(card, work, lessons) for card in cards]
    places = {(one.lesson.book_id, one.lesson.first_page): one for one in everything if one.lesson is not None}

    return MistakeList(
        active=sum(one.state == "active" for one in everything),
        reviewed=sum(one.state == "reviewed" for one in everything),
        subjects=sorted({one.subject for one in everything}),
        lessons=[
            LessonOption(subject=one.subject, lesson=one.lesson) for _, one in sorted(places.items()) if one.lesson is not None
        ],
        mistakes=[
            one
            for one in everything
            if (subject is None or one.subject == subject)
            and (state is None or one.state == state)
            and (unit is None or (one.lesson is not None and one.lesson.unit_number == unit))
            and (lesson is None or (one.lesson is not None and (one.lesson.book_id, one.lesson.first_page) == lesson))
        ],
    )


async def _find(db: AsyncSession, student_id: uuid.UUID, card_id: uuid.UUID) -> tuple[Card, MistakeRead]:
    """
    Raises:
        MistakeNotFoundError: The student has no such card.
    """
    cards, work = await _cards(db, student_id)
    card = next((one for one in cards if one.id == card_id), None)
    if card is None:
        raise MistakeNotFoundError(f"no card {card_id}")

    return card, await _read(card, work, Lessons(db))


async def read_mistake(db: AsyncSession, student_id: uuid.UUID, card_id: uuid.UUID, now: datetime) -> MistakeDetail:
    """The card with its question as it was on the paper. S09 gives it, and refuses while an exam runs.

    Raises:
        MistakeNotFoundError: The student has no such card.
        ExamInProgressError: Solutions wait for the submission.
    """
    card, shown = await _find(db, student_id, card_id)
    answer, exam = card.last
    question_id, attempt_id = answer.question_id, exam.attempt_id
    result = await read_result(db, student_id, attempt_id, now)
    question = next(one for one in result.questions if one.id == question_id)

    return MistakeDetail(**shown.model_dump(), question=question, review_status=result.review_status)


async def _change(db: AsyncSession, student_id: uuid.UUID, card_id: uuid.UUID, event: str, **values: object) -> None:
    written = insert(CardWork).values(student_id=student_id, card_id=card_id, version=1, **values)
    version = await db.scalar(
        written.on_conflict_do_update(
            index_elements=["student_id", "card_id"], set_={**values, "version": CardWork.version + 1}
        ).returning(CardWork.version)
    )
    assert version is not None
    await record_event(db, LEDGER, event, record_id=card_id, record_version=version)


async def save_note(
    db: AsyncSession, student_id: uuid.UUID, card_id: uuid.UUID, operation_id: uuid.UUID, asked: NoteWrite
) -> OperationResult:
    """The student's own words on a card.

    Raises:
        MistakeNotFoundError: The student has no such card.
    """

    async def work() -> MistakeRead:
        await _find(db, student_id, card_id)
        note = asked.note.strip() or None
        await _change(db, student_id, card_id, MISTAKE_NOTE_SAVED, note=note, noted_at=datetime.now(UTC))

        return (await _find(db, student_id, card_id))[1]

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="progress.mistake.note",
        body=NoteOf(card_id=card_id, note=asked.note),
        status_code=200,
        work=work,
    )


async def restore(
    db: AsyncSession, student_id: uuid.UUID, card_id: uuid.UUID, operation_id: uuid.UUID, now: datetime
) -> OperationResult:
    """Take a card back from «راجعتها». One that is not there stays as it is.

    Raises:
        MistakeNotFoundError: The student has no such card.
    """

    async def work() -> MistakeRead:
        _, shown = await _find(db, student_id, card_id)
        if shown.state == "active":
            return shown
        await _change(db, student_id, card_id, MISTAKE_RESTORED, restored_at=now)

        return (await _find(db, student_id, card_id))[1]

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="progress.mistake.restore",
        body=CardRef(card_id=card_id),
        status_code=200,
        work=work,
    )
