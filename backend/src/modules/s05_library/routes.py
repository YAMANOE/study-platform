from collections.abc import Iterable
from functools import partial
from pathlib import Path as FilePath
from typing import Annotated, Any

from anyio import to_thread
from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import FileResponse

from ...infrastructure.config.settings import settings
from ...infrastructure.dependencies import AsyncSessionDep
from ..common.pagination import MAX_INTEGER_ID
from ..s01_identity.student.routes import CurrentStudentDep, get_current_student
from ..s01_identity.study.access import StudyUse, require_study_device
from ..s04_entitlements.access import ENDED_LONG_AGO, require_feature
from ..s09_exams.access import no_exam_running
from . import covers, explanation, lesson_parts, limits, mark, service, trial, versions
from .constants import ACTIVITY_ID_MAX_LENGTH, ACTIVITY_ID_PATTERN
from .schemas import (
    BookContents,
    BookList,
    BookRead,
    CoverList,
    CoverRead,
    ExplanationRead,
    LessonList,
    LessonParts,
    PageRead,
    PreparedPageList,
    SubjectList,
)

UNAUTHENTICATED: dict[int | str, dict[str, Any]] = {401: {"description": "Not authenticated"}}
NO_BOOK: dict[int | str, dict[str, Any]] = {404: {"description": "No such book"}}
LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}
# No page of a book, and nothing printed on one, while an exam runs (D278). What stays open names books, lessons and pages.
EXAM_RUNNING: dict[int | str, dict[str, Any]] = {409: {"description": "An exam is under way"}}
NO_PAGE: dict[int | str, dict[str, Any]] = {404: {"description": "No such book, or no record for this page"}}
TOO_MANY: dict[int | str, dict[str, Any]] = {
    429: {"description": "As many pages as a minute or a day has"},
    503: {"description": "The day's pages could not be counted: try again in a moment"},
}

router = APIRouter(tags=["Library"], dependencies=[Depends(get_current_student)], responses=UNAUTHENTICATED)

BookIdDep = Annotated[str, Path(description="Book id", examples=["MT12_SE1"])]
PageDep = Annotated[int, Path(ge=1, le=MAX_INTEGER_ID, description="Order of the sheet in the PDF, starting at 1")]
ImageWidthQuery = Annotated[
    int | None,
    Query(ge=1, le=10_000, description="Pixels across the screen; one of the page's ``image_widths``. Left out: the widest"),
]

ActivityIdQuery = Annotated[
    str,
    Query(
        alias="activity",
        pattern=ACTIVITY_ID_PATTERN,
        max_length=ACTIVITY_ID_MAX_LENGTH,
        description="Id of an example or a question on a page",
        examples=["MT12_SE1/p104/ex1.q1"],
    ),
]


async def _trial_page(book_id: BookIdDep, page: PageDep, db: AsyncSessionDep) -> bool:
    return await trial.is_trial_page(db, book_id, page)


async def _trial_activity(activity_id: ActivityIdQuery, db: AsyncSessionDep) -> bool:
    return await trial.are_trial_activities(db, [activity_id])


async def _trial_lesson(book_id: BookIdDep, first_page: PageDep, db: AsyncSessionDep) -> bool:
    return await trial.is_trial_lesson(db, book_id, first_page)


FULL_PAGE = require_feature("book.full_page", trial_lesson=_trial_page)


async def _add_covers(request: Request, books: Iterable[BookRead]) -> None:
    urls = await covers.cover_urls(request)
    for book in books:
        book.cover_url = urls.get(book.id)


# The lists stay open to every student: a student without a plan finds the trial lesson in them (D238).
@router.get("/books", summary="List the books")
async def list_books(request: Request, db: AsyncSessionDep) -> BookList:
    """The books with at least one prepared page."""
    listed = await service.list_books(db)
    await _add_covers(request, listed.books)

    return listed


@router.get("/subjects", summary="List my subjects")
async def list_subjects(caller: CurrentStudentDep, request: Request, db: AsyncSessionDep) -> SubjectList:
    """«موادي»: the subjects of the student's field, those without a prepared book too."""
    listed = await service.list_subjects(db, caller.student.grade, caller.student.track)
    await _add_covers(request, (book for subject in listed.subjects for book in subject.books))

    return listed


# Open to every signed-in student, the books that are not loaded too: «موادي» shows them as not ready.
@router.get("/covers", summary="List the covers")
async def list_covers(request: Request) -> CoverList:
    """Every cover there is, also of a book whose pages are not loaded yet."""
    return CoverList(
        covers=[CoverRead(book_id=book, cover_url=url) for book, url in (await covers.cover_urls(request)).items()]
    )


@router.get(
    "/books/{book_id}/cover",
    summary="Read a book's cover",
    response_class=FileResponse,
    responses={
        404: {"description": "No cover of this book"},
        200: {"content": {"image/webp": {}}},
        304: {"description": "The browser's copy is current"},
    },
)
async def read_cover(book_id: BookIdDep, request: Request) -> Response:
    """The official cover, as it was given."""
    file, etag = await to_thread.run_sync(covers.find_cover, settings.LIBRARY_STORAGE_DIR, book_id)

    return image_response(request, file, "image/webp", etag)


def image_headers(etag: str, **more: str) -> dict[str, str]:
    # no-cache: the browser may keep the image, and asks here before each use, so it is not shown after signing out.
    # An image is already compressed. Naming an encoding is what keeps GZipMiddleware from doing it again.
    return {"Cache-Control": "private, no-cache", "ETag": etag, "Content-Encoding": "identity", **more}


def is_current(request: Request, headers: dict[str, str]) -> bool:
    return headers["ETag"] in request.headers.get("If-None-Match", "")


def image_response(request: Request, file: FilePath, media_type: str, etag: str, **more: str) -> Response:
    headers = image_headers(etag, **more)
    if is_current(request, headers):
        return Response(status_code=304, headers=headers)

    return FileResponse(file, media_type=media_type, headers=headers)


@router.get("/books/{book_id}/lessons", summary="List a book's lessons", responses=NO_BOOK)
async def list_lessons(book_id: BookIdDep, db: AsyncSessionDep) -> LessonList:
    """The lessons the prepared pages name."""
    return await service.list_lessons(db, book_id)


@router.get(
    "/books/{book_id}/lessons/{first_page}",
    summary="Read what a lesson's end is made of",
    responses={404: {"description": "No such book, or no lesson that starts on this page"}, **LOCKED, **EXAM_RUNNING},
    dependencies=[
        require_feature("book.lesson_end", trial_lesson=_trial_lesson, after_end=ENDED_LONG_AGO),
        no_exam_running,
    ],
)
async def read_lesson_parts(book_id: BookIdDep, first_page: PageDep, request: Request, db: AsyncSessionDep) -> LessonParts:
    """Its pages as pictures, the rules it prints, and its boxes to check oneself (D120, D255).

    Places and printed names alone. The pictures have the guards of a page.
    """

    def image_url_of(page: int) -> str:
        return str(request.app.url_path_for("read_page_image", book_id=book_id, page=page))

    return await lesson_parts.read_lesson_parts(db, book_id, first_page, image_url_of)


@router.get(
    "/books/{book_id}/contents",
    summary="Read a book's own contents pages",
    responses={**NO_BOOK, **EXAM_RUNNING},
    dependencies=[no_exam_running],
)
async def read_contents(book_id: BookIdDep, request: Request, db: AsyncSessionDep) -> BookContents:
    """Every printed line of them, with its place on the page and the sheet it opens. The pictures have the page's guards."""

    def image_url_of(page: int) -> str:
        return str(request.app.url_path_for("read_page_image", book_id=book_id, page=page))

    return await service.read_contents(db, book_id, image_url_of)


@router.get("/books/{book_id}/pages", summary="List a book's prepared pages", responses=NO_BOOK)
async def list_pages(book_id: BookIdDep, db: AsyncSessionDep) -> PreparedPageList:
    """Which pages can be opened, and the number printed on each: a student knows a page by that one (D121)."""
    return await service.list_pages(db, book_id)


@router.get(
    "/books/{book_id}/pages/{page}",
    summary="Read a page",
    responses={
        **NO_PAGE,
        **LOCKED,
        **TOO_MANY,
        409: {"description": "An exam is under way, or study is on another device"},
    },
    response_model_exclude_unset=True,
    dependencies=[FULL_PAGE, no_exam_running, require_study_device(StudyUse.READ)],
)
async def read_page(
    book_id: BookIdDep, page: PageDep, request: Request, db: AsyncSessionDep, caller: CurrentStudentDep
) -> PageRead:
    """The page's elements and relations. The words are the book's own; the image is at ``image_url``.

    No page while an exam runs (D278). Each page read counts toward the day (D282).
    """
    image_url = str(request.app.url_path_for("read_page_image", book_id=book_id, page=page))

    found = await service.read_page(db, book_id, page, image_url)
    await limits.count_page(caller.student.id, book_id, page)

    return found


@router.get(
    "/books/{book_id}/pages/{page}/image",
    summary="Read a page's image",
    response_class=FileResponse,
    responses={
        **NO_PAGE,
        **LOCKED,
        **TOO_MANY,
        200: {"content": {"image/webp": {}, "image/avif": {}, "image/jpeg": {}, "image/png": {}}},
        409: {"description": "An exam is under way, or study is on another device"},
        304: {"description": "The browser's copy is current"},
    },
    dependencies=[FULL_PAGE, no_exam_running, require_study_device(StudyUse.READ)],
)
async def read_page_image(
    book_id: BookIdDep,
    page: PageDep,
    request: Request,
    db: AsyncSessionDep,
    caller: CurrentStudentDep,
    width: ImageWidthQuery = None,
) -> Response:
    """The page as the book prints it (D45), with the student's code at its edges (D282).

    Whatever its width: a page of 240 pixels can be read when it is enlarged.
    """
    accept = ",".join(request.headers.getlist("Accept"))
    stored = await service.find_image(db, book_id, page)
    image = await to_thread.run_sync(
        partial(
            versions.choose,
            stored.file,
            stored.sha256,
            stored.width,
            accept=accept,
            width=width,
        )
    )
    await limits.count_page(caller.student.id, book_id, page)
    code = caller.student.watermark_code
    headers = image_headers(mark.etag_of(image, code), Vary="Accept")
    if is_current(request, headers):
        return Response(status_code=304, headers=headers)
    drawn = await mark.draw(image, code, page, accept)

    return Response(drawn.content, media_type=drawn.media_type, headers=headers)


@router.get(
    "/explanation",
    summary="Read an activity's explanation",
    responses={
        **LOCKED,
        **TOO_MANY,
        404: {"description": "No such example or question"},
        409: {"description": "An exam is under way, or study is on another device"},
    },
    dependencies=[
        require_feature("video.recorded", trial_lesson=_trial_activity),
        no_exam_running,
        require_study_device(StudyUse.READ),
    ],
)
async def read_explanation(activity_id: ActivityIdQuery, db: AsyncSessionDep, caller: CurrentStudentDep) -> ExplanationRead:
    """What the full-screen player shows. Today a board draft: the book's printed steps with made-up times, no voice.

    The words are the pages' own, so they count toward the day like the pages (D282).
    """
    shown, pages = await explanation.read_explanation_with_pages(db, activity_id)
    for page in pages:
        await limits.count_page(caller.student.id, activity_id.split("/")[0], page)

    return shown
