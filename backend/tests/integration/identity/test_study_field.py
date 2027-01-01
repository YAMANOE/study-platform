"""The student's field (D248), against docs/api-auth.md."""

from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.student.constants import FIELD_CHANGED
from src.modules.s01_identity.student.models import Student
from tests.fixtures.signup import register
from tests.integration.skeleton.test_students import sign_in

FIELDS = "/api/v1/study-fields"
ME = "/api/v1/students/me"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def choose(client: AsyncClient, csrf: str, track: str, operation: UUID | None = None) -> Response:
    headers = {"X-CSRF-Token": csrf, "Idempotency-Key": str(operation or uuid4())}

    return await client.post(f"{ME}/field", json={"track": track}, headers=headers)


async def changes(db: AsyncSession) -> int:
    outbox = LEDGER.outbox
    return await db.scalar(select(func.count()).select_from(outbox).where(outbox.c.event_type == FIELD_CHANGED)) or 0


async def test_anyone_reads_the_fields_and_no_subject_that_is_not_confirmed(client: AsyncClient):
    answer = await client.get(FIELDS)

    assert answer.status_code == 200
    assert (answer.json()["curriculum_version"], answer.json()["grade"]) == ("2026/2027", 12)
    assert [(field["key"], field["subjects"]) for field in answer.json()["fields"]] == [
        ("health", None),
        ("stem", None),
        ("human", None),
        ("business", None),
    ]


async def test_only_staff_read_the_sources(client: AsyncClient):
    assert (await client.get(f"{FIELDS}/sources")).status_code == 401
    await register(client)
    await sign_in(client)

    assert (await client.get(f"{FIELDS}/sources")).status_code == 403


async def test_staff_see_what_is_not_confirmed(superuser_auth_client: AsyncClient):
    plan = (await superuser_auth_client.get(f"{FIELDS}/sources")).json()

    health = plan["fields"][0]
    assert health["subjects"][0] == {"name": "الكيمياء", "exam": "required", "source": "spokesman", "confirmed": False}
    assert plan["sources"]["spokesman"]["date"] == "2026-12-26"


async def test_the_field_is_changed_once_and_recorded(client: AsyncClient, db_session: AsyncSession):
    await register(client, grade=12, track="health")
    csrf = await sign_in(client)
    operation = uuid4()

    answers = [await choose(client, csrf, "stem", operation), await choose(client, csrf, "stem", operation)]

    assert [(answer.status_code, answer.json()) for answer in answers] == [(200, {"track": "stem"})] * 2
    assert (await client.get(ME)).json()["track"] == "stem"
    assert await changes(db_session) == 1
    assert await db_session.scalar(select(Student.version)) == 2


async def test_choosing_the_same_field_changes_nothing(client: AsyncClient, db_session: AsyncSession):
    await register(client, grade=12, track="health")

    assert (await choose(client, await sign_in(client), "health")).status_code == 200
    assert await changes(db_session) == 0


async def test_grade_11_has_no_field(client: AsyncClient, db_session: AsyncSession):
    await register(client, grade=11)

    answer = await choose(client, await sign_in(client), "health")

    assert (answer.status_code, answer.json()["code"]) == (409, "no_field_in_grade")
    assert await changes(db_session) == 0


async def test_an_unknown_field_is_refused(client: AsyncClient):
    await register(client, grade=12)

    assert (await choose(client, await sign_in(client), "law")).status_code == 422


async def test_nobody_chooses_without_a_session(client: AsyncClient):
    assert (await choose(client, "none", "health")).status_code == 401
