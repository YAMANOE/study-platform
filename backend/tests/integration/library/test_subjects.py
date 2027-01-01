"""«موادي» by the student's field, against docs/api-library.md."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.study_field.plan import FILE, read_plan
from src.modules.s05_library import service
from tests.integration.library.conftest import BOOK, Shelf
from tests.integration.skeleton.test_students import register, sign_in

SUBJECTS = "/api/v1/library/subjects"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
def confirmed_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """The plan as it will be once an official source was read for every subject."""
    text = FILE.read_text(encoding="utf-8").replace("confirmed = false", "confirmed = true")
    monkeypatch.setattr(service, "STUDY_PLAN", read_plan(text))


async def listed(client: AsyncClient) -> tuple[bool, dict[str, tuple[str | None, list[str]]]]:
    answer = (await client.get(SUBJECTS)).json()

    return answer["complete"], {
        one["title"]: (one["exam"], [book["id"] for book in one["books"]]) for one in answer["subjects"]
    }


async def signed_in(client: AsyncClient, **more) -> None:
    await register(client, **more)
    await sign_in(client)


async def test_it_needs_a_student(client: AsyncClient):
    assert (await client.get(SUBJECTS)).status_code == 401


async def test_an_unconfirmed_list_does_not_narrow_the_shelf(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    shelf.describe(title="الرياضيات")
    await shelf.load(db_session)
    await signed_in(client, grade=12, track="human")

    assert await listed(client) == (False, {"الرياضيات": (None, [BOOK])})


async def test_another_grades_books_are_not_listed(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    await shelf.load(db_session)
    await signed_in(client, grade=11)

    assert await listed(client) == (False, {})


@pytest.mark.usefixtures("confirmed_plan")
@pytest.mark.parametrize(("track", "there"), [("health", True), ("stem", True), ("human", False), ("business", False)])
async def test_a_field_shows_its_own_subjects(
    client: AsyncClient, shelf: Shelf, db_session: AsyncSession, track: str, there: bool
):
    shelf.describe(title="الرياضيات")
    await shelf.load(db_session)
    await signed_in(client, grade=12, track=track)

    complete, subjects = await listed(client)

    assert complete
    assert ("الرياضيات" in subjects) is there
    assert subjects["اللغة الإنجليزية المتقدمة"] == ("required", [])
    if there:
        assert subjects["الرياضيات"] == ("choice" if track == "health" else "required", [BOOK])


@pytest.mark.usefixtures("confirmed_plan")
async def test_a_title_no_field_names_hides_from_nobody(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    await shelf.load(db_session)
    await signed_in(client, grade=12, track="human")

    _, subjects = await listed(client)

    assert list(subjects)[-1] == "كتاب تجريبي"
    assert subjects["كتاب تجريبي"] == (None, [BOOK])
