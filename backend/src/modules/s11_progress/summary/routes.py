from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Request

from ....infrastructure.dependencies import AsyncSessionDep
from ...common.pagination import ItemsPerPageDep, PageDep
from ...s01_identity.student.routes import CurrentStudentDep
from ...s04_entitlements.access import ENDED_LONG_AGO, require_consent, require_feature
from ...s05_library.covers import cover_urls
from ...s09_exams.clock import NowDep
from .. import record
from ..planner.tasks import Now
from . import books, exams, home, practice, week
from .days import Days
from .schemas import BookDetail, BookSummaryList, ExamDetail, PracticeDetail, StudentHome, TaskDetail

NO_CONSENT: dict[int | str, dict[str, Any]] = {403: {"description": "No consent yet"}}
LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}

router = APIRouter(tags=["Summary"], responses={401: {"description": "Not authenticated"}})

FirstDay = Annotated[date | None, Query(description="With ``last``. Left out, both: the seven days that end today")]
LastDay = Annotated[date | None, Query()]

# What the student did stays theirs to read when a plan ends (D196).


@router.get("/home", summary="Read my home", dependencies=[require_consent("progress.record")], responses=NO_CONSENT)
async def read_home(caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> StudentHome:
    """«لوحتي»: where I stopped, today's tasks, and the last days of tasks, answers and exams. Days are Jordan's."""
    # A submitted exam whose event is still on its way is on the home at once.
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await home.read_home(db, caller.student.id, caller.student.grade, now)


@router.get(
    "/practice",
    summary="Read my answers by day, subject and lesson",
    dependencies=[require_feature("progress.record", after_end=ENDED_LONG_AGO)],
    responses=LOCKED,
)
async def read_practice(
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
    first: FirstDay = None,
    last: LastDay = None,
    subject: Annotated[str | None, Query(max_length=200)] = None,
    page: PageDep = 1,
    items_per_page: ItemsPerPageDep = 20,
) -> PracticeDetail:
    """Of the bank, by their first answer, and of exams handed in. Counts, and no judgement of mastery."""
    days = Days.asked(first, last, Now.at(now).day)
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await practice.read_detail(db, caller.student.id, days, subject, page, items_per_page)


@router.get(
    "/tasks",
    summary="Read my tasks by day",
    dependencies=[require_feature("plan.manual_week", after_end=ENDED_LONG_AGO)],
    responses=LOCKED,
)
async def read_tasks(
    caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep, first: FirstDay = None, last: LastDay = None
) -> TaskDetail:
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await week.read_detail(db, caller.student.id, Days.asked(first, last, Now.at(now).day), now)


@router.get("/books", summary="Read my books", dependencies=[require_consent("book.library")], responses=NO_CONSENT)
async def read_books(request: Request, caller: CurrentStudentDep, db: AsyncSessionDep) -> BookSummaryList:
    """«موادي»: every loaded book of my grade, with its cover, my place, and how many of its questions I wrote in."""
    return await books.read_books(db, caller.student.id, caller.student.grade, await cover_urls(request))


@router.get(
    "/books/{book_id}",
    summary="Read my progress in a book, lesson by lesson",
    dependencies=[require_feature("progress.record", after_end=ENDED_LONG_AGO)],
    responses={**LOCKED, 404: {"description": "No such book"}},
)
async def read_book(
    book_id: Annotated[str, Path(description="Book id", examples=["MT12_SE1"])],
    request: Request,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
) -> BookDetail:
    return await books.read_book(db, caller.student.id, book_id, await cover_urls(request))


@router.get(
    "/exams",
    summary="Read my exams, each by lesson",
    dependencies=[require_feature("exam.results", after_end=ENDED_LONG_AGO)],
    responses=LOCKED,
)
async def read_exams(
    caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep, page: PageDep = 1, items_per_page: ItemsPerPageDep = 10
) -> ExamDetail:
    """Whether each question was right, and neither its words nor its answer: those are in the exam's own result."""
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await exams.read_detail(db, caller.student.id, page, items_per_page)
