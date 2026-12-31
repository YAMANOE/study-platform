"""«أنشئ خطتي»: what the planner knows of the student, its preview, applying it, and taking it back (D143, D144)."""

import hashlib
import json
import uuid
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime

from pydantic import BaseModel
from sqlalchemy import func, insert, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ...common.events import record_event
from ...common.exceptions import ValidationError
from ...common.operations import OperationResult
from ...s05_library.schemas import BookRead, LessonRead
from ...s05_library.service import list_books, list_lessons, list_pages, name_pages
from ...s08_practice.lessons import lessons_worked_through, list_places
from ..ledger import LEDGER
from ..models import ExamRecord
from ..schemas import LessonPlace
from .constants import MINUTES_OF_A_PAGE, PLAN_APPLIED, PLAN_UNDONE, SETTINGS_SAVED, Origin, State
from .exceptions import EmptyPlanError, NothingToUndoError, PreviewStaleError, SettingsChangedError
from .models import PlanRound, PlanSetting, PlanTask
from .schedule import Line, Placed, Session, Time, build, last_day_of, share
from .schemas import (
    LessonChoice,
    PlanApplied,
    PlanApply,
    PlanPreview,
    PlanSettings,
    PlanUndone,
    SessionPlanned,
    SettingsRead,
    SettingsWrite,
    Setup,
    SubjectOutlook,
    SubjectToPlan,
)
from .tasks import Now, change, last_round, state_of, stored_settings


class _Nothing(BaseModel):
    """The body of a request that has none."""


LessonKey = tuple[str, int]
"""A book, and the first page of a lesson in it."""


class UnknownChoiceError(ValidationError):
    """A subject that has no book for this grade, or a lesson that is not in it."""

    public_detail = "The settings name a subject or a lesson that is not among the student's."
    code = "plan_unknown_choice"


# --- the lessons of a grade ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SubjectLessons:
    subject: str
    lessons: list[tuple[BookRead, LessonRead]]
    """In the order they are studied."""


async def _subjects(db: AsyncSession, grade: int) -> list[SubjectLessons]:
    """The subjects of a grade, in the library's order, each with its lessons: the workbook's behind the same lesson of the
    student's book, and one that has no such lesson at the end of its semester."""
    by_subject: dict[str, dict[int, list[BookRead]]] = {}
    for book in (await list_books(db)).books:
        if book.grade == grade:
            by_subject.setdefault(book.title, {}).setdefault(book.semester, []).append(book)

    found = []
    for subject, semesters in by_subject.items():
        ordered: list[tuple[BookRead, LessonRead]] = []
        for _, books in sorted(semesters.items()):
            lessons = {book.id: (await list_lessons(db, book.id)).lessons for book in books}
            workbooks = [(book, lesson) for book in books if book.kind == "workbook" for lesson in lessons[book.id]]
            for book in books:
                if book.kind != "student_book":
                    continue
                for lesson in lessons[book.id]:
                    ordered.append((book, lesson))
                    same = [one for one in workbooks if lesson.lesson_number and _number(one[1]) == _number(lesson)]
                    ordered += same
                    workbooks = [one for one in workbooks if one not in same]
            ordered += workbooks
        if ordered:
            found.append(SubjectLessons(subject, ordered))

    return found


def _number(lesson: LessonRead) -> tuple[str | None, str | None]:
    return lesson.unit_number, lesson.lesson_number


def _place(book: BookRead, lesson: LessonRead) -> LessonPlace:
    return LessonPlace(book_id=book.id, **lesson.model_dump(include=set(LessonPlace.model_fields) - {"book_id"}))


async def _behind(
    db: AsyncSession, student_id: uuid.UUID, subjects: list[SubjectLessons], tasks: list[PlanTask]
) -> set[LessonKey]:
    """The lessons the student is through with: its exam was handed in, every activity of it was worked on, or the tasks
    ticked in the plan cover all its pages."""
    examined = await db.execute(
        select(ExamRecord.lesson_book_id, ExamRecord.lesson_first_page).where(
            ExamRecord.student_id == student_id, ExamRecord.lesson_book_id.is_not(None)
        )
    )
    behind = {(row.lesson_book_id, row.lesson_first_page) for row in examined}
    of_book: defaultdict[str, list[LessonRead]] = defaultdict(list)
    for one in subjects:
        for book, lesson in one.lessons:
            of_book[book.id].append(lesson)
    for book_id, lessons in of_book.items():
        spans = [(lesson.first_page, lesson.last_page) for lesson in lessons]
        behind |= {(book_id, first) for first in await lessons_worked_through(db, student_id, book_id, spans)}
        ticked = _pages_of([task for task in tasks if task.done_at is not None and task.book_id == book_id])
        behind |= {(book_id, first) for first, last in spans if ticked.issuperset(range(first, last + 1))}

    return behind


def _pages_of(tasks: list[PlanTask]) -> set[int]:
    """A task on one question covers no page."""
    return {page for task in tasks if task.activity_id is None for page in range(task.page, task.last_page + 1)}


async def _tasks(db: AsyncSession, student_id: uuid.UUID) -> list[PlanTask]:
    found = await db.scalars(
        select(PlanTask)
        .where(PlanTask.student_id == student_id, PlanTask.removed_at.is_(None))
        .order_by(PlanTask.id)
        .execution_options(populate_existing=True)
    )

    return list(found)


# --- the settings -------------------------------------------------------------------------------------------------


async def read_setup(db: AsyncSession, student_id: uuid.UUID, grade: int, moment: datetime) -> Setup:
    """What the page of «أنشئ خطتي» starts from. Nothing the platform knows is asked for again (D144)."""
    version, settings = await stored_settings(db, student_id)
    subjects = await _subjects(db, grade)
    behind = await _behind(db, student_id, subjects, await _tasks(db, student_id))
    stopped = await _stopped_in(db, student_id)

    return Setup(
        version=version,
        settings=settings or PlanSettings(),
        today=Now.at(moment).day,
        subjects=[
            SubjectToPlan(
                subject=one.subject,
                lessons=[
                    LessonChoice(**_place(book, lesson).model_dump(), behind=(book.id, lesson.first_page) in behind)
                    for book, lesson in one.lessons
                ],
                begins_at=_begins_at(one, None, stopped, behind),
            )
            for one in subjects
        ],
    )


async def _stopped_in(db: AsyncSession, student_id: uuid.UUID) -> dict[str, int]:
    """The page the student stopped on in each book, the last book read first."""
    return {place.book_id: place.page for place in (await list_places(db, student_id)).places}


def _begins_at(subject: SubjectLessons, named: LessonKey | None, stopped: dict[str, int], behind: set[LessonKey]) -> int | None:
    """The lesson the student named, or the one they stopped in, or the first; and from there the first one not behind."""
    keys = [(book.id, lesson.first_page) for book, lesson in subject.lessons]
    begin = 0
    if named is not None:
        begin = keys.index(named)
    else:
        for book_id, page in stopped.items():
            inside = [
                index
                for index, (book, lesson) in enumerate(subject.lessons)
                if book.id == book_id and lesson.first_page <= page <= lesson.last_page
            ]
            if inside:
                begin = inside[0]
                break

    return next((index for index in range(begin, len(keys)) if keys[index] not in behind), None)


async def _write_settings(db: AsyncSession, student_id: uuid.UUID, asked: SettingsWrite, moment: datetime) -> int:
    """
    Raises:
        SettingsChangedError: They are at another version (D212).
    """
    version, _ = await stored_settings(db, student_id)
    if version != asked.version:
        raise SettingsChangedError
    content = asked.settings.model_dump(mode="json")
    written = postgres_insert(PlanSetting).values(student_id=student_id, version=1, content=content, saved_at=moment)
    await db.execute(
        written.on_conflict_do_update(
            index_elements=["student_id"], set_={"content": content, "saved_at": moment, "version": version + 1}
        )
    )
    await record_event(db, LEDGER, SETTINGS_SAVED, record_id=student_id, record_version=version + 1)

    return version + 1


async def save_settings(
    db: AsyncSession, student_id: uuid.UUID, grade: int, operation_id: uuid.UUID, asked: SettingsWrite, moment: datetime
) -> OperationResult:
    """The student's times by themselves, for a week they arrange by hand. Moves no task.

    Raises:
        SettingsChangedError: They are at another version.
        UnknownChoiceError: They name a subject or a lesson that is not the student's.
    """

    async def work() -> SettingsRead:
        _refuse_unknown(await _subjects(db, grade), asked.settings)
        return SettingsRead(version=await _write_settings(db, student_id, asked, moment), settings=asked.settings)

    return await change(db, student_id, operation_id, "plan.settings.save", asked, work)


def _refuse_unknown(subjects: list[SubjectLessons], settings: PlanSettings) -> None:
    lessons = {one.subject: {(book.id, lesson.first_page) for book, lesson in one.lessons} for one in subjects}
    named = {one.subject for one in settings.exams} | {one.subject for one in settings.subjects}
    named |= {one.subject for one in settings.protected if one.subject is not None}
    if not named <= lessons.keys() or any(
        one.first_page is not None and (one.book_id, one.first_page) not in lessons[one.subject] for one in settings.subjects
    ):
        raise UnknownChoiceError("unknown subject or lesson")


# --- the plan -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Proposal:
    preview: PlanPreview
    replaced: list[PlanTask]


def _makes_way(task: PlanTask, now: Now) -> bool:
    """The planner's own, open, not pinned, and not begun today. Everything else stays (D143)."""
    state = state_of(task, now)

    return task.origin == Origin.PLANNER.value and not task.pinned and state in (State.PLANNED, State.MISSED)


async def _propose(db: AsyncSession, student_id: uuid.UUID, grade: int, settings: PlanSettings, now: Now) -> Proposal:
    subjects = await _subjects(db, grade)
    _refuse_unknown(subjects, settings)
    tasks = await _tasks(db, student_id)
    replaced = [task for task in tasks if _makes_way(task, now)]
    stays = [task for task in tasks if task not in replaced]
    ahead = [task for task in stays if state_of(task, now) is not State.MISSED]

    lines = await _lines(db, student_id, subjects, settings, tasks, ahead)
    placed = build(lines, _time(settings, stays, now))
    last_day = last_day_of(now.day)
    preview = PlanPreview(
        fingerprint="",
        first_day=now.day,
        last_day=last_day,
        sessions=await _sessions(db, subjects, settings, [one for one in placed if one.day <= last_day]),
        subjects=[_outlook(line, placed, now.day, last_day) for line in lines],
        replaced=len(replaced),
        kept=len([task for task in stays if task.done_at is None]),
    )
    seen = [preview.model_dump(mode="json"), settings.model_dump(mode="json"), sorted(str(task.id) for task in replaced)]
    preview.fingerprint = hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()

    return Proposal(preview, replaced)


async def _lines(
    db: AsyncSession,
    student_id: uuid.UUID,
    subjects: list[SubjectLessons],
    settings: PlanSettings,
    tasks: list[PlanTask],
    ahead: list[PlanTask],
) -> list[Line]:
    behind = await _behind(db, student_id, subjects, tasks)
    stopped = await _stopped_in(db, student_id)
    chosen = {one.subject: one for one in settings.subjects}
    lines = []
    for one in subjects:
        choice = chosen.get(one.subject)
        if choice is not None and not choice.included:
            continue
        named = (choice.book_id, choice.first_page) if choice and choice.book_id and choice.first_page else None
        begin = _begins_at(one, named, stopped, behind)
        sessions: list[Session] = []
        before: tuple[str | None, str | None] | None = None
        pages_of = {book.id: await list_pages(db, book.id) for book in {book.id: book for book, _ in one.lessons}.values()}
        for book, lesson in one.lessons[begin:] if begin is not None else []:
            if (book.id, lesson.first_page) in behind:
                continue
            # Pages a task that stays covers, done or still to come, are not planned a second time.
            covered = _pages_of([task for task in ahead if task.book_id == book.id])
            pages = [
                page.page
                for page in pages_of[book.id].pages
                if lesson.first_page <= page.page <= lesson.last_page and page.page not in covered
            ]
            spans = share(pages, MINUTES_OF_A_PAGE[book.kind], settings.session_minutes)
            if sessions and spans and _number(lesson) == before:
                # The workbook's part belongs to the lesson, which is not over before it.
                sessions[-1] = replace(sessions[-1], ends_lesson=False)
            sessions += [
                Session(book.id, lesson.first_page, first, last, ends_lesson=index == len(spans) - 1)
                for index, (first, last) in enumerate(spans)
            ]
            before = _number(lesson)
        exams = tuple(sorted(exam.day for exam in settings.exams if exam.subject == one.subject))
        lines.append(Line(one.subject, sessions, exams))

    return lines


def _time(settings: PlanSettings, stays: list[PlanTask], now: Now) -> Time:
    free: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    weekly: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    taken: defaultdict[date, list[tuple[int, int]]] = defaultdict(list)
    planned: defaultdict[date, int] = defaultdict(int)
    for hours in settings.free:
        free[hours.weekday].append((hours.start_minute, hours.end_minute))
    for one in settings.protected:
        if one.weekday is not None:
            weekly[one.weekday].append((one.start_minute, one.end_minute))
        elif one.day is not None:
            taken[one.day].append((one.start_minute, one.end_minute))
    for task in stays:
        if task.day is None or state_of(task, now) is State.MISSED:
            continue
        planned[task.day] += task.minutes
        if task.start_minute is not None:
            taken[task.day].append((task.start_minute, task.start_minute + task.minutes))

    return Time(
        today=now.day,
        minute=now.minute,
        free=free,
        limit=settings.daily_limit_minutes,
        session=settings.session_minutes,
        taken=taken,
        protected_weekly=weekly,
        planned=planned,
    )


async def _sessions(
    db: AsyncSession, subjects: list[SubjectLessons], settings: PlanSettings, placed: list[Placed]
) -> list[SessionPlanned]:
    lessons = {(book.id, lesson.first_page): (book, lesson) for one in subjects for book, lesson in one.lessons}
    names = await name_pages(db, {(one.session.book_id, one.session.page) for one in placed}) if placed else {}
    shown = []
    for one in placed:
        book, lesson = lessons[one.session.book_id, one.session.lesson_first_page]
        shown.append(
            SessionPlanned(
                day=one.day,
                start_minute=one.start_minute,
                minutes=settings.session_minutes,
                subject=one.subject,
                book_id=book.id,
                book_kind=book.kind,
                lesson=_place(book, lesson),
                page=one.session.page,
                last_page=one.session.last_page,
                printed_page_number=names[book.id, one.session.page].printed_page_number,
                reason=one.reason,
            )
        )

    return shown


def _outlook(line: Line, placed: list[Placed], today: date, last_day: date) -> SubjectOutlook:
    ends = [one.day for one in placed if one.subject == line.subject and one.session.ends_lesson]
    lessons = sum(session.ends_lesson for session in line.sessions)
    in_time = sum(day <= last_day for day in ends)
    exam = next((day for day in line.exams if day >= today), None)

    return SubjectOutlook(
        subject=line.subject,
        lessons_finished=in_time,
        lessons_after=lessons - in_time,
        finished_on=ends[-1] if ends and len(ends) == lessons else None,
        exam_on=exam,
        lessons_after_exam=lessons - sum(day < exam for day in ends) if exam else 0,
    )


async def preview(db: AsyncSession, student_id: uuid.UUID, grade: int, settings: PlanSettings, moment: datetime) -> PlanPreview:
    """«جرّب قبل ما تعتمد». Writes nothing, however often it is asked with other hours.

    Raises:
        UnknownChoiceError: It names a subject or a lesson that is not the student's.
    """
    return (await _propose(db, student_id, grade, settings, Now.at(moment))).preview


async def apply(
    db: AsyncSession, student_id: uuid.UUID, grade: int, operation_id: uuid.UUID, asked: PlanApply, moment: datetime
) -> OperationResult:
    """The plan as it was seen, with the times it came from, all at once.

    Raises:
        PreviewStaleError: It would come out another way by now.
        EmptyPlanError: No session fits.
        SettingsChangedError, UnknownChoiceError: As in ``save_settings``.
    """

    async def work() -> PlanApplied:
        proposal = await _propose(db, student_id, grade, asked.settings, Now.at(moment))
        seen = proposal.preview
        if seen.fingerprint != asked.fingerprint:
            raise PreviewStaleError
        if not seen.sessions:
            raise EmptyPlanError
        settings_version = await _write_settings(db, student_id, asked, moment)
        rounds_before = await db.scalar(select(func.max(PlanRound.number)).where(PlanRound.student_id == student_id))
        this = PlanRound(
            id=uuid.uuid4(),
            student_id=student_id,
            number=(rounds_before or 0) + 1,
            first_day=seen.first_day,
            last_day=seen.last_day,
            applied_at=moment,
        )
        db.add(this)
        await db.flush()
        for task in proposal.replaced:
            task.removed_at, task.replaced_by, task.before = moment, this.id, None
            task.version += 1
        await db.flush()
        await db.execute(
            insert(PlanTask),
            [
                {
                    "id": uuid.uuid4(),
                    "student_id": student_id,
                    "origin": Origin.PLANNER.value,
                    "book_id": one.book_id,
                    "lesson_first_page": one.lesson.first_page,
                    "page": one.page,
                    "last_page": one.last_page,
                    "day": one.day,
                    "start_minute": one.start_minute,
                    "minutes": one.minutes,
                    "pinned": False,
                    "reason": one.reason.value,
                    "round_id": this.id,
                    "created_at": moment,
                    "version": 1,
                }
                for one in seen.sessions
            ],
        )
        await record_event(db, LEDGER, PLAN_APPLIED, record_id=this.id, record_version=this.version)

        return PlanApplied(
            id=this.id,
            applied_at=moment,
            first_day=seen.first_day,
            last_day=seen.last_day,
            added=len(seen.sessions),
            replaced=len(proposal.replaced),
            settings_version=settings_version,
        )

    return await change(db, student_id, operation_id, "plan.apply", asked, work)


async def undo(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, moment: datetime) -> OperationResult:
    """Take the last plan back. What the student did since stays: a task they began, finished, pinned or moved.

    The tasks it had replaced return to their hours. One whose hour was taken since returns without an hour. The times the
    student gave are theirs and stay.

    Raises:
        NothingToUndoError: No plan is left to take back.
    """

    async def work() -> PlanUndone:
        round_id = await last_round(db, student_id)
        if round_id is None:
            raise NothingToUndoError
        this = await db.get_one(PlanRound, round_id)
        this.undone_at = moment
        this.version += 1
        found = await db.scalars(
            select(PlanTask)
            .where(PlanTask.student_id == student_id, or_(PlanTask.round_id == round_id, PlanTask.replaced_by == round_id))
            .order_by(PlanTask.id)
            .execution_options(populate_existing=True)
        )
        removed, back = [], []
        for task in found:
            if task.replaced_by == round_id:
                back.append(task)
            elif task.removed_at is None and task.version == 1:
                task.removed_at = moment
                task.version += 1
                removed.append(task)
        await db.flush()
        standing = [
            (one.day, one.start_minute, one.start_minute + one.minutes)
            for one in await _tasks(db, student_id)
            if one.start_minute is not None
        ]
        for task in back:
            task.removed_at = task.replaced_by = None
            task.version += 1
            start = task.start_minute
            if start is not None and any(
                day == task.day and since < start + task.minutes and start < until for day, since, until in standing
            ):
                task.start_minute = None
        await record_event(db, LEDGER, PLAN_UNDONE, record_id=this.id, record_version=this.version)

        return PlanUndone(id=this.id, removed=len(removed), brought_back=len(back))

    return await change(db, student_id, operation_id, "plan.undo", _Nothing(), work)
