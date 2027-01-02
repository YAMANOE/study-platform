"""«امتحاناتك»: the exams on the student's record, with what they got right by lesson."""

import uuid
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...s09_exams.evidence import lessons_asked
from ..models import Evidence, ExamRecord
from ..record import Lessons, count
from ..schemas import Tally
from .practice import exam_lesson
from .schemas import ExamDetail, ExamLesson, ExamOnHome, ExamWithLessons, QuestionOutcome

ON_HOME = 5

LAST_FIRST = (ExamRecord.submitted_at.desc(), ExamRecord.attempt_id)


async def on_home(db: AsyncSession, student_id: uuid.UUID) -> tuple[list[ExamOnHome], bool]:
    """The last ones, and whether there are more."""
    found = await db.scalars(
        select(ExamRecord)
        .where(ExamRecord.student_id == student_id)
        .order_by(*LAST_FIRST)
        .limit(ON_HOME + 1)
        .execution_options(populate_existing=True)
    )
    exams = [ExamOnHome.model_validate(one, from_attributes=True) for one in found]

    return exams[:ON_HOME], len(exams) > ON_HOME


async def read_detail(db: AsyncSession, student_id: uuid.UUID, page: int, items_per_page: int) -> ExamDetail:
    mine = ExamRecord.student_id == student_id
    total = await db.scalar(select(func.count()).select_from(ExamRecord).where(mine)) or 0
    start = (page - 1) * items_per_page
    records = (
        await db.scalars(
            select(ExamRecord)
            .where(mine)
            .order_by(*LAST_FIRST)
            .offset(start)
            .limit(items_per_page)
            .execution_options(populate_existing=True)
        )
    ).all()
    ids = [one.attempt_id for one in records]
    answers: defaultdict[uuid.UUID, list[Evidence]] = defaultdict(list)
    for answer in await db.scalars(
        select(Evidence)
        .where(Evidence.attempt_id.in_(ids))
        .order_by(Evidence.position)
        .execution_options(populate_existing=True)
    ):
        answers[answer.attempt_id].append(answer)
    asked = await lessons_asked(db, ids)
    lessons = Lessons(db)

    async def read(exam: ExamRecord) -> ExamWithLessons:
        whole = Tally()
        groups: dict[tuple[str, int] | None, ExamLesson] = {}
        for answer in answers[exam.attempt_id]:
            named = asked.get(exam.attempt_id, {}).get(answer.question_id)
            book_id, first_page = (named.book_id, named.first_page) if named else exam_lesson(exam) or (None, None)
            place = await lessons.starting_on(book_id, first_page)
            group = groups.setdefault(
                (place.book_id, place.first_page) if place is not None else None, ExamLesson(lesson=place, questions=[])
            )
            group.questions.append(QuestionOutcome(number=answer.position, outcome=answer.outcome))
            count(group, answer.outcome)
            count(whole, answer.outcome)
        named_fields = set(ExamWithLessons.model_fields) - set(Tally.model_fields) - {"lessons"}

        return ExamWithLessons(
            **{name: getattr(exam, name) for name in named_fields}, **whole.model_dump(), lessons=list(groups.values())
        )

    return ExamDetail(
        exams=[await read(one) for one in records],
        total=total,
        page=page,
        items_per_page=items_per_page,
        has_more=start + len(records) < total,
    )
