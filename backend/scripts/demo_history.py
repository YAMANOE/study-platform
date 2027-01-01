"""The weeks behind a demo student, so that «لوحتي» and its sheets have something to show. DEVELOPMENT ONLY.

``scripts.demo_students`` calls it. Everything here is invented: the answers, the work and the two exams of sums, which are
named as a try-out. Nobody answered them, so they are written as rows, with no event behind them, and never through the
services a student uses. Each row has a name of its day, so a second run on the same day changes nothing, and a run on a
later day adds the days between. It needs the books of the student's grade, as the study plan does.
"""

import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.schemas import BookRead, LessonRead
from src.modules.s05_library.service import list_activities, list_books, list_lessons
from src.modules.s07_quality.exam_release import ExamRelease, LessonOfExam, ReleasedOption, ReleasedQuestion
from src.modules.s08_practice.models import BankAttempt, BookPlace, HelpOpening, Sheet
from src.modules.s09_exams.models import Answer, Attempt, Exam
from src.modules.s09_exams.publish import publish_exam
from src.modules.s09_exams.service import IN_PROGRESS, look_at
from src.modules.s11_progress.planner.constants import JORDAN
from src.modules.s11_progress.planner.models import PlanTask

NAMESPACE = uuid.UUID("3b0d3c52-7a55-4b0e-9a65-0d3f0c1e2b77")
WEEKS = 8
RIGHT = (5, 9, 6, 12, 8, 14, 10, 7, 11, 4, 9)
WRONG = (2, 3, 2, 4, 1, 3, 2)
EXAMS = ((9, (True, True, False, None)), (2, (True, True, False)))
"""How many days ago, and each question: right, wrong or left."""


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), JORDAN)


async def _shelf(db: AsyncSession, grade: int) -> list[tuple[BookRead, list[LessonRead]]]:
    """The books of the grade whose lessons are known, the student's books first."""
    books = [one for one in (await list_books(db)).books if one.grade == grade]
    found = [(one, (await list_lessons(db, one.id)).lessons) for one in books]
    return sorted(((book, all_) for book, all_ in found if all_), key=lambda one: one[0].kind != "student_book")


async def _answers(db: AsyncSession, student_id: uuid.UUID, lessons: list[tuple[str, int]], today: date, now: datetime) -> None:
    there = set(await db.scalars(select(BankAttempt.question_id).where(BankAttempt.student_id == student_id)))
    for ago in range(WEEKS * 7):
        day = today - timedelta(days=ago)
        number = day.toordinal()
        right, wrong = RIGHT[number % len(RIGHT)], WRONG[number % len(WRONG)]
        if f"demo-{day:%Y%m%d}-0" in there:
            continue
        for index in range(right + wrong):
            when = min(_at(day, 16, index), now)
            correct = index < right
            book_id, first_page = lessons[(number + index // 4) % len(lessons)]
            name = f"demo-{day:%Y%m%d}-{index}"
            activity_id = f"{book_id}/p{first_page:03d}/{name}"
            shown = not correct and index % 3 == 0
            db.add(
                BankAttempt(
                    student_id=student_id,
                    question_id=name,
                    question_version=1,
                    activity_id=activity_id,
                    book_id=book_id,
                    lesson_first_page=first_page,
                    asked_as="practice",
                    given_at=when,
                    touched_at=when,
                    tries=1,
                    first_option="a",
                    first_correct=correct,
                    first_with_hints=1 if correct and index % 4 == 3 else 0,
                    first_answered_at=when,
                    last_option="a",
                    solved_at=when if correct else None,
                    solved_with_hints=0 if correct else None,
                    solution_opened_at=when if shown else None,
                    finished_at=when,
                )
            )
            if shown:
                db.add(
                    HelpOpening(
                        student_id=student_id, activity_id=activity_id, help="solution", content_version=1, opened_at=when
                    )
                )


async def _tasks(db: AsyncSession, student_id: uuid.UUID, lessons: list[tuple[str, LessonRead]], today: date) -> None:
    """Two a day for the week until today, of which one in three was left."""
    for ago in range(7):
        day = today - timedelta(days=ago)
        # Clear of the private lesson on Wednesday, and today of the hours the planner fills.
        for index, start in enumerate((12 * 60 if ago == 0 else 15 * 60, 18 * 60)):
            task_id = uuid.uuid5(NAMESPACE, f"{student_id}/{day}/{index}")
            # Today has one by hand that is still to do.
            if (ago == 0 and index == 1) or await db.get(PlanTask, task_id) is not None:
                continue
            book_id, lesson = lessons[(day.toordinal() * 2 + index) % len(lessons)]
            done = index == 0 or day.toordinal() % 3 > 0
            at = _at(day, 19)
            db.add(
                PlanTask(
                    id=task_id,
                    student_id=student_id,
                    origin="planner",
                    reason="next_in_book",
                    book_id=book_id,
                    page=lesson.first_page,
                    last_page=lesson.last_page,
                    lesson_first_page=lesson.first_page,
                    minutes=45,
                    created_at=_at(day, 8),
                    day=day,
                    start_minute=start,
                    done_at=at if done else None,
                    done_by="student" if done else None,
                )
            )


async def _places_and_work(
    db: AsyncSession, student_id: uuid.UUID, shelf: list[tuple[BookRead, list[LessonRead]]], now: datetime
) -> None:
    opened = set(await db.scalars(select(BookPlace.book_id).where(BookPlace.student_id == student_id)))
    written = set(await db.scalars(select(Sheet.activity_id).where(Sheet.student_id == student_id)))
    for order, (book, lessons) in enumerate(shelf[:3]):
        reached = lessons[min(3 - order, len(lessons) - 1)] if order < 3 else lessons[0]
        if book.id not in opened:
            page = min(reached.first_page + 2, reached.last_page)
            # The first book is the last one read.
            saved_at = now - timedelta(hours=order + 1)
            db.add(
                BookPlace(student_id=student_id, book_id=book.id, pdf_page=page, activity_id=None, view=None, saved_at=saved_at)
            )
        for index, lesson in enumerate(lessons[: max(4 - order, 1)]):
            questions = [one.activity_id for one in await list_activities(db, book.id, lesson.first_page)]
            # The first lesson is worked through, and the next ones were begun.
            for activity_id in questions if index == 0 else questions[:3]:
                if activity_id not in written:
                    content = {"strokes": [], "typed": ["$x=2$"]}
                    db.add(Sheet(student_id=student_id, activity_id=activity_id, content=content, revision=1, saved_at=now))


def _release(exam_id: str, number: int, subject: str, grade: int, lessons: list[tuple[str, int]], count: int) -> ExamRelease:
    places = [LessonOfExam(book_id=book_id, first_page=first_page) for book_id, first_page in lessons[:count]]
    return ExamRelease(
        id=exam_id,
        title=f"امتحان للتجربة {number}",
        subject=subject,
        grade=11 if grade == 11 else 12,
        kind="unit",
        scope="أسئلة جمع للتجربة فقط، وليست من الكتاب",
        lessons=places,
        duration_minutes=15,
        questions=[
            ReleasedQuestion(
                id=f"q{index + 1}",
                text=f"كم يساوي ${index + 2}+{index + 3}$؟",
                options=[ReleasedOption(id=letter, text=f"${2 * index + 5 + more}$") for more, letter in enumerate("abcd")],
                answer="a",
                solution=[f"${index + 2}+{index + 3}={2 * index + 5}$"],
                lesson=places[index % len(places)],
            )
            for index in range(count)
        ],
    )


async def _exams(
    db: AsyncSession, student_id: uuid.UUID, grade: int, subject: str, lessons: list[tuple[str, int]], now: datetime
) -> None:
    today = now.astimezone(JORDAN).date()
    for number, (ago, answers) in enumerate(EXAMS, start=1):
        exam_id = f"DEMO-{grade}-{number}"
        if await db.scalar(select(Attempt.id).where(Attempt.student_id == student_id, Attempt.exam_id == exam_id)):
            continue
        # Never reviewed, and it says so itself.
        await publish_exam(db, _release(exam_id, number, subject, grade, lessons, len(answers)), allow_unreviewed=True)
        exam = await db.get_one(Exam, exam_id)
        began = _at(today - timedelta(days=ago), 17)
        attempt = Attempt(
            id=uuid.uuid4(),
            student_id=student_id,
            exam_id=exam.id,
            paper_version=exam.version,
            device_id=uuid.uuid4(),
            state=IN_PROGRESS,
            started_at=began,
            duration_seconds=exam.duration_seconds,
            allowance_seconds=0,
            last_contact_at=began + timedelta(seconds=exam.duration_seconds),
            away=False,
            viewing=None,
            last_presence_id=None,
            check_at=began + timedelta(seconds=exam.duration_seconds),
        )
        db.add(attempt)
        await db.flush()
        for index, right in enumerate(answers):
            if right is not None:
                db.add(
                    Answer(
                        attempt_id=attempt.id,
                        question_id=f"q{index + 1}",
                        option_id="a" if right else "b",
                        sequence=1,
                        saved_at=began + timedelta(minutes=index + 1),
                    )
                )
        await db.flush()
        # Its time ran out days ago: it is handed in and marked by the rule of every other exam.
        await look_at(db, attempt.id, now)


async def fill(db: AsyncSession, student_id: uuid.UUID, grade: int, now: datetime) -> bool:
    """Write what is missing of the weeks behind the student. Answers whether there are books to write about."""
    shelf = await _shelf(db, grade)
    if not shelf:
        return False
    today = now.astimezone(JORDAN).date()
    studied = [(book.id, lesson) for book, lessons in shelf for lesson in lessons[:4]]
    places = [(book_id, lesson.first_page) for book_id, lesson in studied]
    await _places_and_work(db, student_id, shelf, now)
    await _tasks(db, student_id, studied, today)
    await _answers(db, student_id, places, today, now)
    await db.commit()

    first, lessons = shelf[0]
    await _exams(db, student_id, grade, first.title, [(first.id, one.first_page) for one in lessons], now)
    await db.commit()

    return True
