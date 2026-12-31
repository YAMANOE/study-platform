"""One student's attempt at an exam: its clock, its answers and its one submission (D130, D131, D133, D160).

Every request about a running attempt goes through ``_contact`` first. It closes the time since the last one, and hands
the attempt in when its time has run out. So the answer is the same to the second whether the student, another device
or the scheduled job is the first to look.
"""

import uuid
from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Literal, cast

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...infrastructure.logging import get_logger
from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s01_identity.student.routes import SignedInStudent
from ..s01_identity.student.service import list_devices
from ..s01_identity.study.access import StudyDevice, StudyUse, check_study_device, require_confirmed
from ..s01_identity.study.exceptions import StudyElsewhereError
from .clock import Clock, Span, read_clock
from .constants import (
    ATTEMPT_MOVED,
    ATTEMPT_STARTED,
    ATTEMPT_SUBMITTED,
    CONTACT_EVERY,
    EXAM_SCORED,
    OUTAGE_ALLOWANCE,
    OUTAGE_FROM,
    SAVE_ANSWER,
)
from .exceptions import (
    AttemptExistsError,
    AttemptNotFoundError,
    AttemptSubmittedError,
    ExamNotFoundError,
    NoSuchOptionError,
    OtherDeviceError,
    StaleAnswerError,
)
from .ledger import LEDGER
from .models import Answer, AnswerChange, Attempt, Exam, ExamKey, ExamPaper, Outage, PlatformFault, Submission
from .schemas import (
    AnswerOf,
    AnswerWrite,
    AttemptRead,
    AttemptRef,
    AttemptStatus,
    AttemptSummary,
    ClockRead,
    ExamList,
    ExamRead,
    LessonRef,
    MarkOf,
    MarkWrite,
    PaperQuestion,
    PresenceWrite,
    Receipt,
    RunningSummary,
    Started,
    StartRef,
    StoredAnswer,
)

logger = get_logger()

IN_PROGRESS, SUBMITTED = "in_progress", "submitted"


def percentage_of(score: int, total: int) -> int:
    """To the nearest whole number, a half going up."""
    return (200 * score + total) // (2 * total)


def _allowance(counted_by_school: bool) -> timedelta:
    """None in a counted school exam: a student could read a question, disconnect and think (D130, 28 Dec 2026)."""
    return timedelta(0) if counted_by_school else OUTAGE_ALLOWANCE


async def has_running_exam(db: AsyncSession, student_id: uuid.UUID) -> bool:
    """Whether the student has an attempt that is not submitted. Changes nothing."""
    found = await db.scalar(select(Attempt.id).where(Attempt.student_id == student_id, Attempt.state == IN_PROGRESS).limit(1))

    return found is not None


async def running_exam(db: AsyncSession, student_id: uuid.UUID, now: datetime) -> uuid.UUID | None:
    """The student's attempt under way, the last one started first. One whose time ran out is handed in before, and
    that commits.
    """
    await _hand_in_due(db, student_id, now)
    found: uuid.UUID | None = await db.scalar(
        select(Attempt.id)
        .where(Attempt.student_id == student_id, Attempt.state == IN_PROGRESS)
        .order_by(Attempt.started_at.desc(), Attempt.id)
        .limit(1)
    )

    return found


async def _hand_in_due(db: AsyncSession, student_id: uuid.UUID, now: datetime) -> None:
    due = await db.scalars(
        select(Attempt.id).where(Attempt.student_id == student_id, Attempt.state == IN_PROGRESS, Attempt.check_at <= now)
    )
    for attempt_id in due.all():
        await look_at(db, attempt_id, now)


# --- the clock ----------------------------------------------------------------------------------------------------


async def _faults(db: AsyncSession, since: datetime, now: datetime) -> tuple[list[Span], bool]:
    """The platform's faults since then, one still open as lasting until now, and whether there is one open."""
    found = await db.execute(
        select(PlatformFault.started_at, PlatformFault.ended_at).where(
            or_(PlatformFault.ended_at.is_(None), PlatformFault.ended_at > since), PlatformFault.started_at < now
        )
    )
    rows = found.all()

    return [(row.started_at, row.ended_at or now) for row in rows], any(row.ended_at is None for row in rows)


async def _clock(db: AsyncSession, attempt: Attempt, now: datetime, lost: Collection[Span] = ()) -> tuple[Clock, bool]:
    """The attempt's clock at ``now``. ``lost`` is a lost connection that is not stored."""
    stored = await db.execute(select(Outage.started_at, Outage.ended_at).where(Outage.attempt_id == attempt.id))
    faults, stopped = await _faults(db, attempt.started_at, now)
    clock = read_clock(
        started_at=attempt.started_at,
        duration=timedelta(seconds=attempt.duration_seconds),
        allowance=timedelta(seconds=attempt.allowance_seconds),
        outages=[*((row.started_at, row.ended_at) for row in stored), *lost],
        faults=faults,
        now=now,
    )

    return clock, stopped


def _silence(attempt: Attempt, now: datetime) -> Span | None:
    """The time since the last contact, when it is long enough to be a lost connection.

    A student who left the page while connected lost no connection.
    """
    if attempt.away or now - attempt.last_contact_at <= OUTAGE_FROM:
        return None

    return attempt.last_contact_at, now


async def _contact(db: AsyncSession, attempt: Attempt, now: datetime, *, same_device: bool = True) -> None:
    """The holder of a locked, running attempt is here at ``now``.

    The silence before a move to another device is not made good: switching gives no time (D160).
    """
    now = max(now, attempt.last_contact_at)
    lost = _silence(attempt, now)
    if lost is not None and same_device:
        db.add(Outage(attempt_id=attempt.id, started_at=lost[0], ended_at=lost[1]))
        await db.flush()
    clock, _ = await _clock(db, attempt, now)

    if lost is None and not attempt.away and attempt.viewing is not None:
        await _add_time(db, attempt.id, attempt.viewing, (clock.ended_at or now) - attempt.last_contact_at)
    if clock.ended_at is not None:
        await _hand_in(db, attempt, clock.ended_at, "time")
        return

    attempt.last_contact_at = now
    attempt.away = False
    attempt.check_at = now + clock.remaining
    await db.flush()


async def _look(db: AsyncSession, attempt: Attempt, now: datetime) -> None:
    """Hand in a locked, running attempt whose time ran out while its holder was silent. Anything else is left as it is.

    Within ``OUTAGE_FROM`` of the last contact it cannot be known yet whether the connection was lost, so nothing is
    decided: the next look is.
    """
    lost = _silence(attempt, now)
    if lost is None and not attempt.away:
        return

    clock, _ = await _clock(db, attempt, now, [lost] if lost else [])
    if clock.ended_at is None:
        attempt.check_at = now + clock.remaining
        await db.flush()
        return
    if lost is not None and clock.ended_at > lost[0]:
        db.add(Outage(attempt_id=attempt.id, started_at=lost[0], ended_at=clock.ended_at))
    await _hand_in(db, attempt, clock.ended_at, "time")


async def _hand_in(db: AsyncSession, attempt: Attempt, at: datetime, by: Literal["student", "time"]) -> Submission:
    """Submit and score a locked, running attempt: the last confirmed choices, once (D130)."""
    key = await db.get_one(ExamKey, (attempt.exam_id, attempt.paper_version))
    paper = await db.get_one(ExamPaper, (attempt.exam_id, attempt.paper_version))
    chosen = await _choices(db, attempt.id)
    right = [one for one in paper.questions if chosen.get(one["id"]) == key.questions[one["id"]]["answer"]]
    submission = Submission(
        attempt_id=attempt.id,
        receipt_id=uuid.uuid4(),
        submitted_at=at,
        submitted_by=by,
        answered=len(chosen),
        correct=len(right),
        score=sum(one["marks"] for one in right),
    )
    db.add(submission)
    attempt.state = SUBMITTED
    attempt.version += 1
    await db.flush()
    for event in (ATTEMPT_SUBMITTED, EXAM_SCORED):
        await record_event(db, LEDGER, event, record_id=attempt.id, record_version=attempt.version)

    return submission


async def _choices(db: AsyncSession, attempt_id: uuid.UUID) -> dict[str, str]:
    found = await db.execute(
        select(Answer.question_id, Answer.option_id).where(Answer.attempt_id == attempt_id, Answer.option_id.is_not(None))
    )

    return {row.question_id: row.option_id for row in found}


async def _add_time(db: AsyncSession, attempt_id: uuid.UUID, question_id: str, spent: timedelta) -> None:
    written = insert(Answer).values(
        attempt_id=attempt_id,
        question_id=question_id,
        sequence=0,
        marked=False,
        spent_ms=max(spent, timedelta(0)) // timedelta(milliseconds=1),
    )
    await db.execute(
        written.on_conflict_do_update(
            index_elements=["attempt_id", "question_id"], set_={"spent_ms": Answer.spent_ms + written.excluded.spent_ms}
        )
    )


# --- finding things -----------------------------------------------------------------------------------------------


async def _lock(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID) -> Attempt:
    """
    Raises:
        AttemptNotFoundError: The student has no such attempt.
    """
    attempt: Attempt | None = await db.scalar(
        select(Attempt)
        .where(Attempt.id == attempt_id, Attempt.student_id == student_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if attempt is None:
        raise AttemptNotFoundError(f"no attempt {attempt_id}")

    return attempt


async def receipt_of(db: AsyncSession, attempt: Attempt) -> Receipt:
    """Of a submitted attempt."""
    submission = await db.get_one(Submission, attempt.id)
    count = await db.scalar(
        select(func.jsonb_array_length(ExamPaper.questions)).where(
            ExamPaper.exam_id == attempt.exam_id, ExamPaper.version == attempt.paper_version
        )
    )

    return Receipt(
        receipt_id=submission.receipt_id,
        attempt_id=attempt.id,
        submitted_at=submission.submitted_at,
        submitted_by=cast(Literal["student", "time"], submission.submitted_by),
        answered=submission.answered,
        question_count=count or 0,
    )


async def _elsewhere(db: AsyncSession, attempt: Attempt) -> OtherDeviceError:
    """What a device that may not go on with the attempt is told."""
    saved = (
        await db.execute(
            select(func.count(), func.max(Answer.saved_at)).where(
                Answer.attempt_id == attempt.id, Answer.option_id.is_not(None)
            )
        )
    ).one()
    return OtherDeviceError(attempt.id, saved[0], saved[1])


async def _may_go_on(db: AsyncSession, caller: SignedInStudent, device_id: uuid.UUID, use: StudyUse) -> StudyDevice | None:
    """The caller's place of study, when this is the device that holds the attempt and study is on it."""
    devices = (await list_devices(db, caller.student.id, caller.browser_key)).devices
    if not any(device.current and device.id == device_id for device in devices):
        return None
    try:
        return await check_study_device(db, caller, use)
    except StudyElsewhereError:
        return None


async def _reach(
    db: AsyncSession, caller: SignedInStudent, attempt_id: uuid.UUID, use: StudyUse
) -> tuple[Attempt, OtherDeviceError | None]:
    """The locked attempt, and why this device may not go on with it when it runs.

    A running attempt is open on one device: the one it was started on or moved to, and only while that is the
    student's active study device (D160). For ``WRITE`` the place of study is held until the caller commits, so an
    answer cannot land after study moved. Another device that only looks takes no place, not even a free one. The
    place comes before the attempt, always: two requests then never wait for each other.

    Raises:
        AttemptNotFoundError: The student has no such attempt.
    """
    row = (
        await db.execute(
            select(Attempt.device_id, Attempt.state).where(Attempt.id == attempt_id, Attempt.student_id == caller.student.id)
        )
    ).one_or_none()
    study: StudyDevice | None = None
    if row is not None and row.state == IN_PROGRESS:
        study = await _may_go_on(db, caller, row.device_id, use)

    attempt = await _lock(db, caller.student.id, attempt_id)
    if attempt.state == SUBMITTED or (study is not None and study.device_id == attempt.device_id):
        return attempt, None

    return attempt, await _elsewhere(db, attempt)


async def _arrive(
    db: AsyncSession,
    caller: SignedInStudent,
    attempt_id: uuid.UUID,
    now: datetime,
    use: StudyUse = StudyUse.WRITE,
    presence: tuple[uuid.UUID, PresenceWrite] | None = None,
) -> Attempt:
    """A request about the attempt came in. What follows from the time alone is committed before anything else is done.

    Raises:
        AttemptNotFoundError: The student has no such attempt.
        OtherDeviceError: It is running on another device.
    """
    attempt, refused = await _reach(db, caller, attempt_id, use)
    if refused is not None:
        await _look(db, attempt, now)
        await db.commit()
        if attempt.state == IN_PROGRESS:
            raise refused
    elif attempt.state == IN_PROGRESS and (presence is None or presence[0] != attempt.last_presence_id):
        if presence is not None and presence[1].viewing is not None:
            await _require_on_paper(db, attempt, presence[1].viewing)
        await _contact(db, attempt, now)
        if presence is not None:
            attempt.last_presence_id, said = presence
            attempt.away, attempt.viewing = said.away, said.viewing
    await db.commit()

    return attempt


async def _require_on_paper(db: AsyncSession, attempt: Attempt, question_id: str, option_id: str | None = None) -> None:
    """
    Raises:
        NoSuchOptionError: The attempt's paper has no such question, or the question no such option.
    """
    wanted: dict[str, object] = {"id": question_id}
    if option_id is not None:
        wanted["options"] = [{"id": option_id}]
    found = await db.scalar(
        select(ExamPaper.version).where(
            ExamPaper.exam_id == attempt.exam_id,
            ExamPaper.version == attempt.paper_version,
            ExamPaper.questions.contains([wanted]),
        )
    )
    if found is None:
        raise NoSuchOptionError(f"{question_id}/{option_id} is not on the paper")


async def lesson_of_exam(db: AsyncSession, exam_id: str) -> LessonRef | None:
    """
    Raises:
        ExamNotFoundError: No such exam.
    """
    row = (await db.execute(select(Exam.lesson_book_id, Exam.lesson_first_page).where(Exam.id == exam_id))).one_or_none()
    if row is None:
        raise ExamNotFoundError(f"no exam {exam_id}")

    return LessonRef(book_id=row[0], first_page=row[1]) if row[0] is not None else None


async def exam_of_attempt(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID) -> str:
    """
    Raises:
        AttemptNotFoundError: The student has no such attempt.
    """
    exam_id: str | None = await db.scalar(
        select(Attempt.exam_id).where(Attempt.id == attempt_id, Attempt.student_id == student_id)
    )
    if exam_id is None:
        raise AttemptNotFoundError(f"no attempt {attempt_id}")

    return exam_id


# --- before the exam ----------------------------------------------------------------------------------------------


async def list_exams(
    db: AsyncSession,
    student_id: uuid.UUID,
    grade: int,
    now: datetime,
    lesson: LessonRef | None,
    caller: SignedInStudent | None = None,
) -> ExamList:
    """The exams of the student's grade and any other they have an attempt at, or those of one lesson. With ``caller``,
    also where a running one stands for that device.
    """
    wanted = or_(Exam.grade == grade, Attempt.id.is_not(None))
    if lesson is not None:
        wanted = (Exam.lesson_book_id == lesson.book_id) & (Exam.lesson_first_page == lesson.first_page)

    return ExamList(exams=await _read_exams(db, student_id, now, wanted, caller))


async def read_exam(db: AsyncSession, caller: SignedInStudent, exam_id: str, now: datetime) -> ExamRead:
    """
    Raises:
        ExamNotFoundError: No such exam.
    """
    found = await _read_exams(db, caller.student.id, now, Exam.id == exam_id, caller)
    if not found:
        raise ExamNotFoundError(f"no exam {exam_id}")

    return found[0]


async def _read_exams(
    db: AsyncSession, student_id: uuid.UUID, now: datetime, wanted, caller: SignedInStudent | None
) -> list[ExamRead]:
    await _hand_in_due(db, student_id, now)
    found = await db.execute(
        select(Exam, Attempt, Submission)
        .outerjoin(Attempt, (Attempt.exam_id == Exam.id) & (Attempt.student_id == student_id))
        .outerjoin(Submission, Submission.attempt_id == Attempt.id)
        .where(wanted)
        .order_by(Exam.subject, Exam.title, Exam.id)
        .execution_options(populate_existing=True)
    )

    read = []
    for exam, attempt, submission in found.tuples().all():
        running = None
        if caller is not None and attempt is not None and attempt.state == IN_PROGRESS:
            running = await _running_summary(db, caller, attempt, now)
        read.append(_exam_read(exam, attempt, submission, running))

    return read


async def _running_summary(db: AsyncSession, caller: SignedInStudent, attempt: Attempt, now: datetime) -> RunningSummary:
    """Looking changes nothing. For the holder a lost connection is made good; moving to another device gives no time."""
    here = await _may_go_on(db, caller, attempt.device_id, StudyUse.READ) is not None
    lost = _silence(attempt, now) if here else None
    clock, stopped = await _clock(db, attempt, now, [lost] if lost else [])

    return RunningSummary(
        remaining_ms=clock.remaining // timedelta(milliseconds=1),
        ends_at=clock.ended_at or now + clock.remaining,
        stopped_by_fault=stopped,
        answered=len(await _choices(db, attempt.id)),
        other_device=not here,
    )


def _exam_read(exam: Exam, attempt: Attempt | None, submission: Submission | None, running: RunningSummary | None) -> ExamRead:
    summary = None
    if attempt is not None:
        summary = AttemptSummary(
            id=attempt.id,
            state=cast(Literal["in_progress", "submitted"], attempt.state),
            started_at=attempt.started_at,
            submitted_at=submission and submission.submitted_at,
            score=submission and submission.score,
            percentage=submission and percentage_of(submission.score, exam.total_marks),
            running=running,
        )

    return ExamRead(
        **{
            name: getattr(exam, name)
            for name in (
                "id",
                "title",
                "subject",
                "grade",
                "kind",
                "scope",
                "curriculum_version",
                "question_count",
                "total_marks",
                "counted_by_school",
                "review_status",
            )
        },
        lesson=LessonRef(book_id=exam.lesson_book_id, first_page=exam.lesson_first_page)
        if exam.lesson_book_id is not None and exam.lesson_first_page is not None
        else None,
        lessons=[LessonRef.model_validate(one) for one in exam.lessons],
        duration_minutes=exam.duration_seconds // 60,
        outage_allowance_seconds=int(_allowance(exam.counted_by_school).total_seconds()),
        attempt=summary,
    )


async def start(
    db: AsyncSession, caller: SignedInStudent, exam_id: str, operation_id: uuid.UUID, now: datetime
) -> OperationResult:
    """Make the paper available and start its clock. The caller reads the paper right after.

    Raises:
        ExamNotFoundError: No such exam.
        StudyElsewhereError, DeviceNotRegisteredError, DeviceUnknownError: This is not the device the student studies on.
        AttemptExistsError: The student has their one attempt already.
    """
    student_id = caller.student.id

    async def work() -> Started:
        exam = await db.get(Exam, exam_id, populate_existing=True)
        if exam is None:
            raise ExamNotFoundError(f"no exam {exam_id}")
        study = await check_study_device(db, caller, StudyUse.WRITE)
        assert study is not None

        attempt_id = await db.scalar(
            insert(Attempt)
            .values(
                id=uuid.uuid4(),
                student_id=student_id,
                exam_id=exam.id,
                paper_version=exam.version,
                device_id=study.device_id,
                state=IN_PROGRESS,
                started_at=now,
                duration_seconds=exam.duration_seconds,
                allowance_seconds=int(_allowance(exam.counted_by_school).total_seconds()),
                last_contact_at=now,
                away=False,
                check_at=now + timedelta(seconds=exam.duration_seconds),
                version=1,
            )
            .on_conflict_do_nothing(index_elements=["student_id", "exam_id"])
            .returning(Attempt.id)
        )
        if attempt_id is None:
            existing = await db.scalar(select(Attempt.id).where(Attempt.student_id == student_id, Attempt.exam_id == exam.id))
            assert existing is not None
            raise AttemptExistsError(existing)

        await record_event(db, LEDGER, ATTEMPT_STARTED, record_id=attempt_id, record_version=1)

        return Started(attempt_id=attempt_id)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="exams.start",
        body=StartRef(exam_id=exam_id),
        status_code=201,
        work=work,
    )


# --- during the exam ----------------------------------------------------------------------------------------------


async def _status(db: AsyncSession, attempt: Attempt) -> AttemptStatus:
    """As of the last contact, which the request itself has just been."""
    clock = receipt = None
    if attempt.state == SUBMITTED:
        receipt = await receipt_of(db, attempt)
    else:
        read, stopped = await _clock(db, attempt, attempt.last_contact_at)
        clock = ClockRead(
            remaining_ms=read.remaining // timedelta(milliseconds=1),
            ends_at=attempt.last_contact_at + read.remaining,
            allowance_left_ms=read.allowance_left // timedelta(milliseconds=1),
            stopped_by_fault=stopped,
            contact_every_ms=CONTACT_EVERY // timedelta(milliseconds=1),
        )

    return AttemptStatus(
        id=attempt.id,
        exam_id=attempt.exam_id,
        state=cast(Literal["in_progress", "submitted"], attempt.state),
        clock=clock,
        receipt=receipt,
    )


async def read_attempt(db: AsyncSession, caller: SignedInStudent, attempt_id: uuid.UUID, now: datetime) -> AttemptRead:
    """The paper as it was at the start, with the last confirmed answers and the time left. After submission, the receipt.

    Raises:
        AttemptNotFoundError: The student has no such attempt.
        OtherDeviceError: It is running on another device.
    """
    attempt = await _arrive(db, caller, attempt_id, now, StudyUse.READ)
    status = await _status(db, attempt)
    exam = await db.get_one(Exam, attempt.exam_id)
    running = attempt.state == IN_PROGRESS
    questions: list[PaperQuestion] = []
    if running:
        paper = await db.get_one(ExamPaper, (attempt.exam_id, attempt.paper_version))
        questions = [PaperQuestion.model_validate(one) for one in paper.questions]
    answers = await db.scalars(select(Answer).where(Answer.attempt_id == attempt.id).execution_options(populate_existing=True))

    return AttemptRead(
        **status.model_dump(),
        title=exam.title,
        subject=exam.subject,
        kind=cast(Literal["lesson", "unit"], exam.kind),
        counted_by_school=exam.counted_by_school,
        questions=questions,
        answers=[_stored(answer) for answer in answers] if running else [],
    )


def _stored(answer: Answer) -> StoredAnswer:
    return StoredAnswer.model_validate(answer, from_attributes=True)


async def be_present(
    db: AsyncSession,
    caller: SignedInStudent,
    attempt_id: uuid.UUID,
    operation_id: uuid.UUID,
    now: datetime,
    asked: PresenceWrite,
) -> AttemptStatus:
    """The open paper says that it is there, and which question is on the screen. The answer is the time left.

    It needs no stored answer to be safe to repeat: a second copy finds its own id and does nothing, and an older one
    can only say that the connection worked, which it did.

    Raises:
        AttemptNotFoundError: The student has no such attempt.
        OtherDeviceError: It is running on another device.
        NoSuchOptionError: The paper has no such question.
    """
    attempt = await _arrive(db, caller, attempt_id, now, presence=(operation_id, asked))

    return await _status(db, attempt)


async def _open_for_change(db: AsyncSession, caller: SignedInStudent, attempt_id: uuid.UUID) -> Attempt:
    """The locked attempt, if it may still be changed from this device.

    Raises:
        AttemptSubmittedError, OtherDeviceError: Why not.
    """
    attempt, refused = await _reach(db, caller, attempt_id, StudyUse.WRITE)
    if attempt.state == SUBMITTED:
        raise AttemptSubmittedError(await receipt_of(db, attempt))
    if refused is not None:
        raise refused

    return attempt


async def _answer_row(db: AsyncSession, attempt_id: uuid.UUID, question_id: str) -> Answer:
    row = await db.get(Answer, (attempt_id, question_id), populate_existing=True)
    if row is None:
        row = Answer(attempt_id=attempt_id, question_id=question_id)
        db.add(row)

    return row


async def save_answer(
    db: AsyncSession,
    caller: SignedInStudent,
    attempt_id: uuid.UUID,
    operation_id: uuid.UUID,
    now: datetime,
    asked: AnswerWrite,
) -> OperationResult:
    """Store a choice. Answering is what lets the web say that it was saved (D130).

    Raises:
        AttemptNotFoundError, NoSuchOptionError: There is nothing to answer.
        AttemptSubmittedError: It came after the submission, or after the time ran out.
        OtherDeviceError: The attempt moved to another device.
        StaleAnswerError: A later choice is stored already.
    """
    await _arrive(db, caller, attempt_id, now)

    async def work() -> StoredAnswer:
        attempt = await _open_for_change(db, caller, attempt_id)
        await _require_on_paper(db, attempt, asked.question_id, asked.option_id)
        row = await _answer_row(db, attempt.id, asked.question_id)
        if asked.sequence <= row.sequence:
            raise StaleAnswerError(_stored(row))

        row.option_id, row.sequence, row.saved_at = asked.option_id, asked.sequence, now
        db.add(
            AnswerChange(
                attempt_id=attempt.id,
                question_id=asked.question_id,
                sequence=asked.sequence,
                option_id=asked.option_id,
                saved_at=now,
            )
        )
        attempt.version += 1
        await db.flush()
        await record_event(db, LEDGER, SAVE_ANSWER, record_id=attempt.id, record_version=attempt.version)

        return _stored(row)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{caller.student.id}",
        operation_id=operation_id,
        action="exams.answer",
        body=AnswerOf(attempt_id=attempt_id, **asked.model_dump()),
        status_code=200,
        work=work,
    )


async def mark_question(
    db: AsyncSession,
    caller: SignedInStudent,
    attempt_id: uuid.UUID,
    operation_id: uuid.UUID,
    now: datetime,
    asked: MarkWrite,
) -> OperationResult:
    """«علّم للمراجعة»: a note to come back, which says nothing about the answer (D132).

    Raises:
        As ``save_answer``.
    """
    await _arrive(db, caller, attempt_id, now)

    async def work() -> StoredAnswer:
        attempt = await _open_for_change(db, caller, attempt_id)
        await _require_on_paper(db, attempt, asked.question_id)
        row = await _answer_row(db, attempt.id, asked.question_id)
        row.marked = asked.marked
        await db.flush()

        return _stored(row)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{caller.student.id}",
        operation_id=operation_id,
        action="exams.mark",
        body=MarkOf(attempt_id=attempt_id, **asked.model_dump()),
        status_code=200,
        work=work,
    )


async def _is_running(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID) -> bool:
    state = await db.scalar(select(Attempt.state).where(Attempt.id == attempt_id, Attempt.student_id == student_id))

    return bool(state == IN_PROGRESS)


async def move_here(
    db: AsyncSession,
    caller: SignedInStudent,
    attempt_id: uuid.UUID,
    operation_id: uuid.UUID,
    now: datetime,
) -> OperationResult:
    """Go on with the same attempt on this device. The one before may answer no more (D160).

    The attempt follows the study device, and study came here with the password («بعد التحقّق»): S01 checks it when
    study moves, and this asks whether it did.

    It gives no time: what passed since the other device was last heard of is spent. The allowance goes on from where
    it was.

    Raises:
        AttemptNotFoundError: The student has no such attempt.
        StudyElsewhereError, DeviceNotRegisteredError, DeviceUnknownError: Study is not on this device.
        StudyConfirmationRequiredError: It came here without the password.
    """
    student_id = caller.student.id
    asked = AttemptRef(attempt_id=attempt_id)

    async def work() -> AttemptRef:
        study: StudyDevice | None = None
        if await _is_running(db, student_id, attempt_id):
            study = await check_study_device(db, caller, StudyUse.WRITE)
        attempt = await _lock(db, student_id, attempt_id)
        if study is None or attempt.state == SUBMITTED or attempt.device_id == study.device_id:
            return asked

        require_confirmed(study)
        await _contact(db, attempt, now, same_device=False)
        if attempt.state == IN_PROGRESS:
            attempt.device_id = study.device_id
            attempt.viewing = None
            attempt.version += 1
            await db.flush()
            await record_event(db, LEDGER, ATTEMPT_MOVED, record_id=attempt.id, record_version=attempt.version)

        return asked

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{caller.student.id}",
        operation_id=operation_id,
        action="exams.move",
        body=asked,
        status_code=200,
        work=work,
    )


async def submit(
    db: AsyncSession,
    caller: SignedInStudent,
    attempt_id: uuid.UUID,
    operation_id: uuid.UUID,
    now: datetime,
) -> OperationResult:
    """«تسليم». However often it arrives, and whoever was first, the student or the clock, the receipt is one (D130).

    Raises:
        AttemptNotFoundError: The student has no such attempt.
        OtherDeviceError: It is running on another device.
    """
    asked = AttemptRef(attempt_id=attempt_id)
    await _arrive(db, caller, attempt_id, now)

    async def work() -> Receipt:
        attempt, refused = await _reach(db, caller, attempt_id, StudyUse.WRITE)
        if attempt.state == IN_PROGRESS:
            if refused is not None:
                raise refused
            await _hand_in(db, attempt, now, "student")

        return await receipt_of(db, attempt)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{caller.student.id}",
        operation_id=operation_id,
        action="exams.submit",
        body=asked,
        status_code=200,
        work=work,
    )


# --- when nobody asks ---------------------------------------------------------------------------------------------


async def look_at(db: AsyncSession, attempt_id: uuid.UUID, now: datetime) -> bool:
    """Hand the attempt in if its time ran out, and commit. Answers whether it is submitted now."""
    attempt = await db.scalar(
        select(Attempt).where(Attempt.id == attempt_id).with_for_update().execution_options(populate_existing=True)
    )
    if attempt is None:
        return False
    if attempt.state == IN_PROGRESS:
        await _look(db, attempt, now)
    await db.commit()

    return bool(attempt.state == SUBMITTED)


async def submit_due(sessions: async_sessionmaker[AsyncSession], now: datetime, *, limit: int = 1000) -> int:
    """Hand in every attempt whose time ran out, though nobody came back to it. Answers how many.

    Each has a transaction of its own, so one that fails leaves the others alone.
    """
    async with sessions() as db:
        due = await db.scalars(
            select(Attempt.id)
            .where(Attempt.state == IN_PROGRESS, Attempt.check_at <= now)
            .order_by(Attempt.check_at)
            .limit(limit)
        )
        waiting = list(due)

    submitted = 0
    for attempt_id in waiting:
        try:
            async with sessions() as db:
                submitted += await look_at(db, attempt_id, now)
        except Exception as error:
            # The type alone, as for events: a message can quote a student's data.
            logger.error(f"Attempt {attempt_id} was not submitted at its end: {type(error).__name__}")

    return submitted
