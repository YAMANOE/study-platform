"""The student's record: what S08 and S09 report, kept once, and read back (D87, D140, D251)."""

import uuid
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..s05_library.exceptions import BookNotFoundError
from ..s05_library.schemas import LessonRead
from ..s05_library.service import list_books, list_lessons
from ..s08_practice.evidence import HelpEvidence
from ..s09_exams.evidence import AttemptEvidence, read_evidence
from ..s09_exams.service import list_exams
from .constants import EVIDENCE_RECORDED
from .ledger import LEDGER
from .models import Evidence, ExamRecord, HelpRecord
from .planner.evidence import lesson_examined
from .schemas import ExamOnRecord, IdeaRecord, IdeaTry, LessonPlace, LessonRecord, ProgressRecord, SubjectRecord, Tally

# --- keeping ------------------------------------------------------------------------------------------------------


async def keep_attempt(db: AsyncSession, found: AttemptEvidence) -> bool:
    """Put an attempt on the record in the caller's transaction, unless this version or a later one is there.

    A later version replaces every answer of the one before: that is how a corrected key arrives (D43). The row is
    locked by the write itself, so of two at once the second finds the first one's version.
    """
    values = {name: value for name, value in asdict(found).items() if name != "questions"}
    written = postgres_insert(ExamRecord).values(**values)
    kept = await db.scalar(
        written.on_conflict_do_update(
            index_elements=["attempt_id"],
            set_={name: written.excluded[name] for name in values if name != "attempt_id"},
            where=written.excluded.version > ExamRecord.version,
        ).returning(ExamRecord.attempt_id)
    )
    if kept is None:
        return False

    await db.execute(delete(Evidence).where(Evidence.attempt_id == found.attempt_id))
    await db.execute(
        insert(Evidence), [{"attempt_id": found.attempt_id, "cause": None, **asdict(one)} for one in found.questions]
    )
    await record_event(db, LEDGER, EVIDENCE_RECORDED, record_id=found.attempt_id, record_version=found.version)
    await lesson_examined(db, found.student_id, found.lesson_book_id, found.lesson_first_page, found.submitted_at)

    return True


async def keep_help(db: AsyncSession, found: HelpEvidence) -> None:
    await db.execute(postgres_insert(HelpRecord).values(**asdict(found)).on_conflict_do_nothing())


async def catch_up(db: AsyncSession, student_id: uuid.UUID, grade: int, now: datetime) -> None:
    """Put submitted exams on the record whose event has not come yet, and commit.

    Events travel once a minute, and a student who opens the page right after submitting must not read that there is
    nothing. The event finds the attempt kept when it comes, and changes nothing.
    """
    exams = (await list_exams(db, student_id, grade, now, None)).exams
    submitted = {one.attempt.id for one in exams if one.attempt is not None and one.attempt.state == "submitted"}
    known = set(await db.scalars(select(ExamRecord.attempt_id).where(ExamRecord.student_id == student_id)))
    # Sorted, so two requests take their rows in one order and never wait on each other.
    for attempt_id in sorted(submitted - known):
        found = await read_evidence(db, attempt_id)
        if found is not None:
            await keep_attempt(db, found)
    await db.commit()


# --- reading ------------------------------------------------------------------------------------------------------


class Lessons:
    """The lessons of the books, each book asked for once."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._books: dict[str, list[LessonRead]] = {}

    async def _of(self, book_id: str) -> list[LessonRead]:
        if book_id not in self._books:
            try:
                self._books[book_id] = (await list_lessons(self._db, book_id)).lessons
            except BookNotFoundError:
                self._books[book_id] = []

        return self._books[book_id]

    async def starting_on(self, book_id: str | None, first_page: int | None) -> LessonPlace | None:
        if book_id is None:
            return None
        found = next((one for one in await self._of(book_id) if one.first_page == first_page), None)

        return self._place(book_id, found)

    async def around(self, book_id: str, page: int) -> LessonPlace | None:
        found = next((one for one in await self._of(book_id) if one.first_page <= page <= one.last_page), None)

        return self._place(book_id, found)

    @staticmethod
    def _place(book_id: str, lesson: LessonRead | None) -> LessonPlace | None:
        if lesson is None:
            return None

        return LessonPlace(book_id=book_id, **lesson.model_dump(include=set(LessonPlace.model_fields) - {"book_id"}))


async def evidence_of(db: AsyncSession, student_id: uuid.UUID) -> list[tuple[Evidence, ExamRecord]]:
    """Every answer on the record with its exam, in the order they were handed in."""
    found = await db.execute(
        select(Evidence, ExamRecord)
        .join(ExamRecord, ExamRecord.attempt_id == Evidence.attempt_id)
        .where(ExamRecord.student_id == student_id)
        .order_by(ExamRecord.submitted_at, ExamRecord.attempt_id, Evidence.position)
        .execution_options(populate_existing=True)
    )

    return list(found.tuples())


def count(tally: Tally, outcome: str) -> None:
    setattr(tally, outcome, getattr(tally, outcome) + 1)


async def read_record(db: AsyncSession, student_id: uuid.UUID) -> ProgressRecord:
    """What the student answered right and wrong, by subject, exam, idea and lesson. It judges nothing."""
    lessons = Lessons(db)
    subjects: dict[tuple[str, int], SubjectRecord] = {}
    exams: dict[uuid.UUID, ExamOnRecord] = {}
    ideas: dict[tuple[str, int, str], IdeaRecord] = {}
    in_lesson: dict[tuple[str, int], LessonRecord] = {}

    def subject_of(subject: str, grade: int) -> SubjectRecord:
        return subjects.setdefault(
            (subject, grade), SubjectRecord(subject=subject, grade=grade, exams=[], ideas=[], lessons=[])
        )

    def lesson_of(subject: SubjectRecord, place: LessonPlace) -> LessonRecord:
        key = (place.book_id, place.first_page)
        if key not in in_lesson:
            in_lesson[key] = LessonRecord(lesson=place)
            subject.lessons.append(in_lesson[key])
        return in_lesson[key]

    for answer, exam in await evidence_of(db, student_id):
        subject = subject_of(exam.subject, exam.grade)
        if exam.attempt_id not in exams:
            exams[exam.attempt_id] = ExamOnRecord.model_validate(
                {name: getattr(exam, name) for name in ExamOnRecord.model_fields if name not in Tally.model_fields}
            )
            subject.exams.insert(0, exams[exam.attempt_id])
        count(subject, answer.outcome)
        count(exams[exam.attempt_id], answer.outcome)
        if answer.idea is None:
            subject.without_idea += 1
        else:
            key = (exam.subject, exam.grade, answer.idea)
            if key not in ideas:
                ideas[key] = IdeaRecord(idea=answer.idea)
                subject.ideas.append(ideas[key])
            count(ideas[key], answer.outcome)
            if answer.outcome != "blank":
                ideas[key].tries.append(
                    IdeaTry(
                        attempt_id=exam.attempt_id,
                        exam_title=exam.title,
                        question_number=answer.position,
                        submitted_at=exam.submitted_at,
                        outcome=answer.outcome,
                    )
                )
        place = await lessons.starting_on(exam.lesson_book_id, exam.lesson_first_page)
        if place is not None:
            lesson = lesson_of(subject, place)
            count(lesson, answer.outcome)
            if answer.idea is not None and answer.idea not in lesson.ideas:
                lesson.ideas.append(answer.idea)

    helped: defaultdict[tuple[str, int], dict[str, set[str]]] = defaultdict(lambda: {"hints": set(), "solutions": set()})
    openings = await db.scalars(select(HelpRecord).where(HelpRecord.student_id == student_id).order_by(HelpRecord.opened_at))
    rows = openings.all()
    books = {book.id: book for book in (await list_books(db)).books} if rows else {}
    for opening in rows:
        book_id, sheet, _ = opening.activity_id.split("/")
        place = await lessons.around(book_id, int(sheet[1:]))
        if place is None or book_id not in books:
            continue
        lesson_of(subject_of(books[book_id].title, books[book_id].grade), place)
        kind = "solutions" if opening.help == "solution" else "hints"
        helped[place.book_id, place.first_page][kind].add(opening.activity_id)
    for key_of_lesson, opened in helped.items():
        in_lesson[key_of_lesson].hints = len(opened["hints"])
        in_lesson[key_of_lesson].solutions = len(opened["solutions"])

    for subject in subjects.values():
        subject.lessons.sort(key=lambda one: (one.lesson.book_id, one.lesson.first_page))

    return ProgressRecord(subjects=sorted(subjects.values(), key=lambda one: (-one.grade, one.subject)))
