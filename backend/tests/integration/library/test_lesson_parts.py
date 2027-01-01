"""What a lesson's end is made of, over HTTP, against docs/api-library.md. The book is made up."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.lesson_parts import is_check
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, record
from tests.integration.skeleton.test_students import sign_in

LESSONS = f"/api/v1/library/books/{BOOK}/lessons"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


def page_with(page: int, *elements: tuple[str, str, dict[str, Any]]) -> dict[str, Any]:
    content = record(page)
    base = {name: value for name, value in content["elements"][3].items() if name not in ("number", "text", "id", "type")}
    prefix = f"{BOOK}/p{page:03d}/"

    def made(order: int, key: str, kind: str, more: dict[str, Any]) -> dict[str, Any]:
        parent = more.pop("inside", None)
        return {
            **base,
            "id": prefix + key,
            "type": kind,
            "reading_order": order,
            "parent_id": prefix + parent if parent else None,
            "text": "نص",
            **more,
        }

    listed = [made(order, *element) for order, element in enumerate(elements)]
    # Out of reading order on purpose.
    return {**content, "elements": listed[::-1], "relations": []}


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> AsyncClient:
    question = {"number": "a"}
    shelf.put(
        10,
        page_with(
            10,
            ("law1", "definition_law", {"printed_label": "نظرية", "name": "قاعدة $x^n$"}),
            ("law2", "definition_law", {"printed_label": "نتائج", "name": None}),
            ("ex1", "example", {"printed_label": "مثال 1"}),
            ("ex1.q1", "question", {"number": "1", "inside": "ex1"}),
            ("pr1", "practice", {"printed_label": "أتحقَّق من فهمي"}),
            ("pr1.a", "question", question | {"inside": "pr1"}),
            ("pr1.b", "question", {"number": "b", "inside": "pr1"}),
            ("pr1.b.i", "question", {"number": "i", "inside": "pr1.b"}),
            ("pr2", "practice", {"printed_label": "أتدرَّب"}),
            ("pr2.a", "question", question | {"inside": "pr2"}),
        ),
    )
    shelf.put(
        11,
        page_with(
            11,
            ("law1", "definition_law", {"printed_label": "مفهوم أساسي", "name": "حدّ"}),
            ("pr1", "practice", {"printed_label": "أتحقّق من تعلّمي"}),
        ),
    )
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    return client


async def test_the_pages_the_rules_and_the_boxes_to_check_oneself(student: AsyncClient):
    answer = await student.get(f"{LESSONS}/10")

    assert answer.status_code == 200
    parts = answer.json()
    assert (parts["first_page"], parts["last_page"]) == (10, 12)
    assert [(one["page"], one["printed_page_number"]) for one in parts["pages"]] == [(10, "8"), (11, "9"), (12, "10")]
    assert parts["pages"][0]["image_url"] == f"/api/v1/library/books/{BOOK}/pages/10/image"

    example = {"activity_id": f"{BOOK}/p010/ex1", "page": 10, "label": "مثال 1"}
    after = {"activity_id": f"{BOOK}/p012/ex1", "page": 12, "label": "مثال 1"}
    assert [(one["page"], one["label"], one["name"], one["example"]) for one in parts["laws"]] == [
        (10, "نظرية", "قاعدة $x^n$", example),
        (10, "نتائج", None, example),
        (11, "مفهوم أساسي", "حدّ", after),
    ]
    # The words over a branch are no question, other boxes are not these, and one with nothing to solve is left out.
    assert [(one["id"], one["label"], one["questions"]) for one in parts["checks"]] == [
        (f"{BOOK}/p010/pr1", "أتحقَّق من فهمي", [f"{BOOK}/p010/pr1.a", f"{BOOK}/p010/pr1.b.i"])
    ]
    assert "SECRET" not in answer.text


async def test_a_lesson_that_is_not_there(student: AsyncClient):
    for path, code in ((f"{LESSONS}/11", "lesson_not_found"), ("/api/v1/library/books/NOPE/lessons/10", "book_not_found")):
        answer = await student.get(path)
        assert (answer.status_code, answer.json()["code"]) == (404, code)
    assert (await student.get(f"{LESSONS}/0")).status_code == 422


@pytest.mark.parametrize(
    ("label", "is_one"),
    [
        ("أتحقَّق من فهمي", True),
        ("أتحقّق من فهمي", True),
        ("أتحقّق من تعلّمي", True),
        ("أتحقّق", True),
        ("أتحقَّق:", True),
        ("أتحقّق من صحّة الفرضية", False),
        ("أختبر فرضيّتي", False),
        ("أتأمّل الصورة", False),
        ("أتدرَّب وأحُلُّ المسائل", False),
        ("التقويمُ الذاتيُّ", False),
        (None, False),
    ],
)
def test_the_box_is_known_however_its_vowels_are_written(label: str | None, is_one: bool):
    assert is_check(label) is is_one
