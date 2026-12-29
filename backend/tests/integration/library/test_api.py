"""The library over HTTP, against docs/api-library.md."""

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.models import BookPage
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, png, record
from tests.integration.skeleton.test_students import sign_in

LIBRARY = "/api/v1/library"
PAGES = f"{LIBRARY}/books/{BOOK}/pages"
EVERY_PATH = [f"{LIBRARY}/books", f"{LIBRARY}/books/{BOOK}/lessons", PAGES, f"{PAGES}/10", f"{PAGES}/10/image"]

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> AsyncClient:
    """A signed-in student, with the three pages loaded."""
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    return client


@pytest.mark.parametrize("path", [*EVERY_PATH, f"{LIBRARY}/books/NOPE/lessons", f"{PAGES}/13"])
async def test_nothing_answers_without_a_session(client: AsyncClient, shelf: Shelf, db_session: AsyncSession, path: str):
    await shelf.load(db_session)

    answer = await client.get(path)

    assert (answer.status_code, answer.json()["detail"]) == (401, "Not authenticated")


@pytest.mark.parametrize("path", EVERY_PATH)
async def test_an_account_that_is_not_a_students_is_refused(
    auth_client: AsyncClient, shelf: Shelf, db_session: AsyncSession, path: str
):
    await shelf.load(db_session)

    answer = await auth_client.get(path)

    assert (answer.status_code, answer.json()["code"]) == (404, "student_not_found")


async def test_the_books(student: AsyncClient, db_session: AsyncSession):
    expected = {
        "id": BOOK,
        "title": "كتاب تجريبي",
        "kind": "student_book",
        "grade": 12,
        "semester": 1,
        "page_count": 40,
        "pages_available": [10, 12],
        "pages_prepared": 3,
        "review_status": "unreviewed",
        "trial_lesson": None,
    }
    assert (await student.get(f"{LIBRARY}/books")).json() == {"books": [expected]}

    await db_session.execute(update(BookPage).where(BookPage.pdf_page > 10).values(review_status="reviewed"))
    await db_session.commit()
    assert (await student.get(f"{LIBRARY}/books")).json()["books"][0]["review_status"] == "unreviewed"

    await db_session.execute(update(BookPage).values(review_status="reviewed"))
    await db_session.commit()
    assert (await student.get(f"{LIBRARY}/books")).json()["books"][0]["review_status"] == "reviewed"


async def test_the_prepared_pages(student: AsyncClient):
    pages = [{"page": page, "printed_page_number": str(page - 2)} for page in (10, 11, 12)]
    assert (await student.get(PAGES)).json() == {"pages": pages}

    nowhere = await student.get(f"{LIBRARY}/books/NOPE/pages")
    assert (nowhere.status_code, nowhere.json()["code"]) == (404, "book_not_found")


async def test_the_lessons(student: AsyncClient):
    lesson = {
        "unit_number": "1",
        "unit_name": "وحدة",
        "lesson_number": "2",
        "lesson_name": "درس",
        "first_page": 10,
        "last_page": 12,
        "prepared": True,
    }

    assert (await student.get(f"{LIBRARY}/books/{BOOK}/lessons")).json() == {"lessons": [lesson]}


async def test_a_lesson_missing_a_page_is_not_prepared(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    for page in (10, 11, 12):
        shelf.put(page, record(page, last=13))
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    lesson = (await client.get(f"{LIBRARY}/books/{BOOK}/lessons")).json()["lessons"][0]

    assert (lesson["last_page"], lesson["prepared"]) == (13, False)


async def test_a_page(student: AsyncClient):
    answer = await student.get(f"{PAGES}/11")
    page = answer.json()
    elements = {element["id"].rsplit("/", 1)[1]: element for element in page["elements"]}

    assert answer.status_code == 200
    assert {name: page[name] for name in page if name not in ("elements", "relations")} == {
        "book_id": BOOK,
        "page": 11,
        "printed_page_number": "9",
        "width": 6,
        "height": 8,
        "image_url": f"{PAGES}/11/image",
        "previous_page": 10,
        "next_page": 12,
        "lesson": {"lesson_number": "2", "lesson_name": "درس", "first_page": 10, "last_page": 12},
        "review_status": "unreviewed",
    }
    assert [element["reading_order"] for element in page["elements"]] == list(range(8))
    assert elements["ex1"]["printed_label"] == "مثال 1"
    assert elements["ex1"]["result"] == "$4$"
    assert (elements["ex1.s1"]["step_number"], elements["ex1.s1"]["reason"]) == (1, "بالجمع")
    assert elements["ex1.s1"]["parent_id"] == f"{BOOK}/p011/ex1"
    assert elements["q1"]["number"] == "7"
    assert (elements["f1.a"]["label"], elements["f1.a"]["part_kind"]) == ("$A$", "label")
    assert (elements["f1.x"]["label"], elements["f1.x"]["text"]) == (None, "1 2 3")
    assert elements["e1"]["latex"] == "y=x"
    assert "latex" not in elements["q1"]
    assert elements["q1"]["step_number"] is None
    step_of = {"type": "solution_step_of", "source": f"{BOOK}/p011/ex1.s1", "target": f"{BOOK}/p011/ex1"}
    assert step_of in page["relations"]


async def test_the_readers_working_data_never_leaves(student: AsyncClient):
    answer = await student.get(f"{PAGES}/11")

    assert "SECRET" not in answer.text
    for name in ("anchor_words", "anchor_drawings", "anchor_images", "text_layer", "position_source", "source_lines"):
        assert f'"{name}"' not in answer.text
    assert [element["unresolved"] for element in answer.json()["elements"]] == ["unsettled"] + [None] * 7


async def test_the_first_and_last_pages_have_one_neighbour(student: AsyncClient):
    first, last = (await student.get(f"{PAGES}/10")).json(), (await student.get(f"{PAGES}/12")).json()

    assert (first["previous_page"], first["next_page"]) == (None, 11)
    assert (last["previous_page"], last["next_page"]) == (11, None)


@pytest.mark.parametrize("rest", ["", "/image"])
async def test_what_is_not_there(student: AsyncClient, rest: str):
    no_page = await student.get(f"{PAGES}/13{rest}")
    no_book = await student.get(f"{LIBRARY}/books/NOPE/pages/10{rest}")

    assert (no_page.status_code, no_page.json()["code"]) == (404, "page_not_prepared")
    assert (no_book.status_code, no_book.json()["code"]) == (404, "book_not_found")


@pytest.mark.parametrize("rest", ["", "/image"])
@pytest.mark.parametrize("page", ["ten", "0", "-1", "3000000000"])
async def test_a_page_number_no_column_can_hold(student: AsyncClient, page: str, rest: str):
    assert (await student.get(f"{PAGES}/{page}{rest}")).status_code == 422


async def test_the_lessons_of_an_unknown_book(student: AsyncClient):
    answer = await student.get(f"{LIBRARY}/books/NOPE/lessons")

    assert (answer.status_code, answer.json()["code"]) == (404, "book_not_found")


async def test_the_image_is_the_original_and_private(student: AsyncClient):
    answer = await student.get(f"{PAGES}/10/image", headers={"Accept-Encoding": "gzip"})

    assert (answer.status_code, answer.content) == (200, png(shade=10))
    assert answer.headers["content-type"] == "image/png"
    assert answer.headers["cache-control"] == "private, no-cache"

    again = await student.get(f"{PAGES}/10/image", headers={"If-None-Match": answer.headers["etag"]})
    assert (again.status_code, again.content) == (304, b"")

    other = await student.get(f"{PAGES}/11/image", headers={"If-None-Match": answer.headers["etag"]})
    assert other.status_code == 200
