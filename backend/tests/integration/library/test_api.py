"""The library over HTTP, against docs/api-library.md."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from anyio import to_thread
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library import layouts
from src.modules.s05_library.models import BookPage
from src.modules.s05_library.service import list_activities
from src.modules.s06_content_prep.page_record import PageRecord
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, png, record
from tests.integration.skeleton.test_students import register, sign_in

LIBRARY = "/api/v1/library"
PAGES = f"{LIBRARY}/books/{BOOK}/pages"
EVERY_PATH = [
    f"{LIBRARY}/books",
    f"{LIBRARY}/books/{BOOK}/lessons",
    f"{LIBRARY}/books/{BOOK}/lessons/10",
    f"{LIBRARY}/books/{BOOK}/contents",
    PAGES,
    f"{PAGES}/10",
    f"{PAGES}/10/image",
]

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
        "cover_url": None,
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

    assert (await student.get(f"{LIBRARY}/books/{BOOK}/lessons")).json() == {"lessons": [lesson], "other_parts": []}


async def test_the_parts_of_a_book_that_are_in_no_lesson(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    unit = {"kind": "unit", "number": "1", "name": "وحدة"}

    def outside(page: int, sections: list[dict[str, Any]], heading: str = "", top: str = "", doubt: str | None = None):
        content = record(page)
        example, paragraph = content["elements"][:2]
        blank = {name: value for name, value in example.items() if name not in ("printed_label", "result")}
        shelf.put(
            page,
            {
                **content,
                "sections": sections,
                "elements": [
                    {**paragraph, "role": "running_header" if top else "body", "text": top or "نص", "unresolved": doubt},
                    {**blank, "type": "heading", "level": 1 if heading else 2, "text": heading or "عنوان فرعي"},
                ],
                "relations": [],
            },
        )

    outside(1, [], "المقدمة")
    outside(2, [], "الفهرس")
    outside(3, [], "الفهرس")
    outside(6, [unit], "الوحدة 1 وحدة Unit")
    outside(7, [unit])
    outside(8, [unit], "الوحدة 1: وحدة", top="أستعد", doubt="حروف مشوّهة")
    outside(9, [unit], "الوحدة 1: وحدة", top="أستعد")
    outside(13, [unit], "اختبار الوحدة Unit Test")
    outside(14, [unit], "اختبار الوحدة Unit Test")
    outside(15, [], "ملحقات")
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    answer = (await client.get(f"{LIBRARY}/books/{BOOK}/lessons")).json()

    parts = [(part["unit_number"], part["title"], part["first_page"], part["last_page"]) for part in answer["other_parts"]]
    assert parts == [
        (None, "المقدمة", 1, 1),
        (None, "الفهرس", 2, 3),
        ("1", None, 6, 7),
        ("1", "أستعد", 8, 9),
        ("1", "اختبار الوحدة", 13, 14),
        (None, "ملحقات", 15, 15),
    ]
    assert [lesson["first_page"] for lesson in answer["lessons"]] == [10]


async def test_a_lesson_missing_a_page_is_not_prepared(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    for page in (10, 11, 12):
        shelf.put(page, record(page, last=13))
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    lesson = (await client.get(f"{LIBRARY}/books/{BOOK}/lessons")).json()["lessons"][0]

    assert (lesson["last_page"], lesson["prepared"]) == (13, False)


async def test_the_lines_of_an_element_are_sent_on_it_alone(shelf: Shelf, student: AsyncClient, db_session: AsyncSession):
    content = record(11)
    first = content["elements"][0]
    left, top, right, bottom = first["bbox"]
    first["line_boxes"] = [[0.5, top, right, top + 0.03], [left, top + 0.04, right, bottom]]
    shelf.put(11, content)
    await shelf.load(db_session)

    elements = (await student.get(f"{PAGES}/11")).json()["elements"]

    assert {one["id"]: one["line_boxes"] for one in elements if "line_boxes" in one} == {first["id"]: first["line_boxes"]}


async def test_a_page(student: AsyncClient):
    answer = await student.get(f"{PAGES}/11")
    page = answer.json()
    elements = {element["id"].rsplit("/", 1)[1]: element for element in page["elements"]}

    assert answer.status_code == 200
    assert {name: page[name] for name in page if name not in ("elements", "relations", "layout")} == {
        "book_id": BOOK,
        "page": 11,
        "printed_page_number": "9",
        "width": 6,
        "height": 8,
        "image_url": f"{PAGES}/11/image",
        "image_widths": [6],
        "previous_page": 10,
        "next_page": 12,
        "lesson": {"lesson_number": "2", "lesson_name": "درس", "first_page": 10, "last_page": 12},
        "review_status": "unreviewed",
        "help_closed": None,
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


async def test_a_page_says_where_it_opens_and_what_it_is_read_in(student: AsyncClient, shelf: Shelf):
    layout = (await student.get(f"{PAGES}/11")).json()["layout"]

    # These pages are blank and 8 pixels high: the shape is what is checked here, the places in test_page_layout.py.
    assert set(layout) == {"rows", "parts", "figures"}
    assert [unit for row in layout["rows"] for unit in row["units"]] == [f"{BOOK}/p011/ex1", f"{BOOK}/p011/q1"]
    assert [figure["id"] for figure in layout["figures"]] == [f"{BOOK}/p011/f1"]
    kept = list(shelf.storage.glob("layouts/*/*.json"))
    assert len(kept) == 1

    kept[0].write_text(json.dumps({"rows": [], "parts": [], "figures": [], "contents": []}))
    assert (await student.get(f"{PAGES}/11")).json()["layout"]["rows"] == []
    # Half a file is no layout, and is made again.
    kept[0].write_text("{")
    assert (await student.get(f"{PAGES}/11")).json()["layout"] == layout


async def test_a_page_whose_picture_is_gone_is_read_without_a_layout(student: AsyncClient, shelf: Shelf):
    for picture in shelf.storage.glob("pages/*/*.png"):
        picture.unlink()

    answer = await student.get(f"{PAGES}/11")

    assert (answer.status_code, answer.json()["layout"]) == (200, None)


async def test_the_command_makes_the_missing_layouts(
    shelf: Shelf, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
):
    image = png(shade=3)
    sha256 = hashlib.sha256(image).hexdigest()
    place = shelf.storage / f"pages/{sha256[:2]}/{sha256}.png"
    place.parent.mkdir(parents=True)
    place.write_bytes(image)
    stored = PageRecord.model_validate(record(10)).model_dump(mode="json")
    pages = [(f"pages/{sha256[:2]}/{sha256}.png", sha256, stored, "b" * 64), ("pages/no.png", "0" * 64, stored, "c" * 64)]

    async def missing(root: Path) -> tuple[int, list[tuple[str, str, dict[str, Any], str]]]:
        return 5, pages

    monkeypatch.setattr(layouts, "_missing", missing)

    assert await to_thread.run_sync(layouts.main, []) == 1
    said_by_it = capsys.readouterr()
    assert "5 pages, 1 layouts made" in said_by_it.out and "pages/no.png" in said_by_it.err
    assert (shelf.storage / layouts.file_of(sha256, "b" * 64)).is_file()


def contents_page(page: int, lines: list[tuple[str, str]], *, heading: str | None) -> dict[str, Any]:
    prefix = f"{BOOK}/p{page:03d}"
    common = {"position_source": "text_layer"}
    cells = [
        {"row": row, "column": column, "text": text} for row, words in enumerate(lines) for column, text in enumerate(words)
    ]
    table = {
        "id": f"{prefix}/t1",
        "type": "table",
        "reading_order": 1 if heading else 0,
        "bbox": [0.1, 0.3, 0.9, 0.8],
        "direction": "rtl",
        "cells": cells,
        **common,
    }
    titles = (
        [
            {
                "id": f"{prefix}/h1",
                "type": "heading",
                "level": 1,
                "reading_order": 0,
                "bbox": [0.3, 0.1, 0.7, 0.2],
                "text": heading,
            }
        ]
        if heading
        else []
    )
    return {
        **record(page),
        "sections": [],
        "elements": [*({**one, **common} for one in titles), table],
        "relations": [],
    }


async def test_the_books_own_contents_pages(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    first = [("الوحدة 1 وحدة", "7"), ("الدرس 2 درس", "8"), ("اختبار نهاية الوحدة", "30")]
    shelf.put(3, contents_page(3, first, heading="قائمة المحتويات"))
    shelf.put(4, contents_page(4, [("الوحدة 2 أخرى", "9"), ("ملحقات", "10")], heading=None))
    # A table, and not of lines that end in page numbers.
    shelf.put(5, contents_page(5, [("السرعة", "كبيرة")], heading=None))
    await shelf.load(db_session)
    # No plan and no consent: the words are in the list of lessons already.
    await register(client)
    await sign_in(client)

    pages = (await client.get(f"{LIBRARY}/books/{BOOK}/contents")).json()["pages"]

    assert [(page["page"], page["image_url"]) for page in pages] == [(3, f"{PAGES}/3/image"), (4, f"{PAGES}/4/image")]
    assert [
        (line["kind"], line["label"], line["title"], line["page"], line["first_page"], line["unit"])
        for line in pages[0]["lines"]
    ] == [
        ("unit", "الوحدة 1", "وحدة", None, None, 0),
        # Printed 8 is the sheet 10, where the lesson starts. Printed 30 is not prepared.
        ("lesson", "الدرس 2", "درس", 10, 10, 0),
        ("part", None, "اختبار نهاية الوحدة", None, None, 0),
    ]
    assert [line["page"] for line in pages[1]["lines"]] == [11, 12]


async def test_a_contents_line_finds_a_sheet_that_prints_no_number(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    lines = contents_page(3, [("المقدمة", "4"), ("الوحدة 1 وحدة", "10"), ("ملحق", "30")], heading="قائمة المحتويات")
    for page, content in {3: lines, **{page: record(page) for page in (4, 10, 11, 12)}}.items():
        content["page"]["printed_page_number"] = str(page) if page >= 10 else None
        shelf.put(page, content)
    await shelf.load(db_session)
    await register(client)
    await sign_in(client)

    (page,) = (await client.get(f"{LIBRARY}/books/{BOOK}/contents")).json()["pages"]

    assert [line["page"] for line in page["lines"]] == [4, 10, None]


async def test_a_book_without_contents_pages(student: AsyncClient):
    assert (await student.get(f"{LIBRARY}/books/{BOOK}/contents")).json() == {"pages": []}
    assert (await student.get(f"{LIBRARY}/books/NOPE/contents")).status_code == 404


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


async def test_words_over_branches_are_no_activity(shelf: Shelf, db_session: AsyncSession):
    content = record(11)
    question = next(element for element in content["elements"] if element["type"] == "question")
    branches = [
        {**question, "id": f"{question['id']}.{letter}", "parent_id": question["id"], "number": letter, "reading_order": order}
        for order, letter in ((8, "a"), (9, "b"))
    ]
    content["elements"] += branches
    shelf.put(11, content)
    await shelf.load(db_session)

    listed = [one.activity_id for one in await list_activities(db_session, BOOK, 10) if one.page == 11]

    assert listed == [f"{BOOK}/p011/ex1", f"{BOOK}/p011/q1.a", f"{BOOK}/p011/q1.b"]
