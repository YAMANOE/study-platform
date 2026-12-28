"""Student accounts over HTTP: registration, the session, devices and the operation id (D157, D160, D207)."""

import asyncio
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.student.models import Student, StudentDevice
from src.modules.s01_identity.user.models import User

PASSWORD = "Passw0rd!x"
STUDENTS = "/api/v1/students/"
DEVICES = "/api/v1/students/me/devices"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def register(client: AsyncClient, username: str = "ahmad_11", operation: UUID | str | None = None, **more) -> Response:
    return await client.post(
        STUDENTS,
        json={"username": username, "password": PASSWORD, **more},
        headers={"Idempotency-Key": str(operation or uuid4())},
    )


async def sign_in(client: AsyncClient, username: str = "ahmad_11") -> str:
    """Sign in and answer the CSRF token."""
    answer = await client.post("/api/v1/auth/login", data={"username": username, "password": PASSWORD})
    assert answer.status_code == 200, answer.text

    return str(answer.json()["csrf_token"])


async def add_device(client: AsyncClient, csrf: str, name: str = "Phone", operation: UUID | None = None) -> Response:
    headers = {"X-CSRF-Token": csrf, "Idempotency-Key": str(operation or uuid4())}

    return await client.post(DEVICES, json={"name": name}, headers=headers)


async def count(db: AsyncSession, what) -> int:
    return await db.scalar(select(func.count()).select_from(what)) or 0


async def test_register_sign_in_me_sign_out(client: AsyncClient):
    registered = await register(client)
    assert registered.status_code == 201
    assert set(registered.json()) == {"id", "username", "family_phone", "created_at"}
    UUID(registered.json()["id"])
    assert (await client.get(f"{STUDENTS}me")).status_code == 401

    csrf = await sign_in(client)
    me = await client.get(f"{STUDENTS}me")
    assert (me.status_code, me.json()) == (200, registered.json())

    assert (await client.post("/api/v1/auth/logout")).status_code == 403
    assert (await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})).status_code == 200
    assert (await client.get(f"{STUDENTS}me")).status_code == 401


async def test_the_base_routes_work_for_an_account_without_an_email(client: AsyncClient):
    await register(client)
    csrf = await sign_in(client)

    assert (await client.get("/api/v1/users/me")).json()["email"] is None
    assert (await client.get("/api/v1/auth/check-auth")).json()["authenticated"] is True
    asked = await client.post(
        "/api/v1/auth/email/change-request",
        json={"new_email": "ahmad@example.com", "password": PASSWORD},
        headers={"X-CSRF-Token": csrf},
    )
    assert asked.status_code < 500


async def test_the_id_survives_a_new_username(client: AsyncClient):
    student_id = (await register(client)).json()["id"]
    csrf = await sign_in(client)

    renamed = await client.patch("/api/v1/users/ahmad_11", json={"username": "ahmad_12"}, headers={"X-CSRF-Token": csrf})
    me = (await client.get(f"{STUDENTS}me")).json()

    assert renamed.status_code == 200
    assert (me["id"], me["username"]) == (student_id, "ahmad_12")


async def test_a_taken_username_is_refused_and_leaves_nothing(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    refused = await register(client)

    assert (refused.status_code, refused.json()["code"]) == (409, "username_taken")
    assert await count(db_session, Student) == 1
    assert await count(db_session, User) == 1
    assert await count(db_session, LEDGER.outbox) == 1
    assert await count(db_session, LEDGER.operations) == 1


async def test_siblings_share_a_phone_and_neither_answer_shows_it(client: AsyncClient):
    phone = "+962790000000"
    alone = await register(client, "ahmad_11", family_phone=phone)
    shared = await register(client, "omar_12", family_phone=phone)

    assert (alone.status_code, shared.status_code) == (201, 201)
    assert set(alone.json()) == set(shared.json())
    assert alone.json()["id"] != shared.json()["id"]
    assert "ahmad" not in shared.text


async def test_a_student_cannot_look_up_another_account(client: AsyncClient):
    """The same refusal for a name that exists and one that does not."""
    await register(client, "omar_12")
    await register(client)
    await sign_in(client)

    there = await client.get("/api/v1/users/omar_12")
    not_there = await client.get("/api/v1/users/nobody_1")

    assert (there.status_code, not_there.status_code) == (403, 403)
    assert there.json()["detail"] == not_there.json()["detail"]
    assert (await client.get("/api/v1/users/ahmad_11")).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"username": "Ahmad", "password": PASSWORD},
        {"username": "ahmad", "password": "weak"},
        {"username": "ahmad"},
        {"username": "ahmad", "password": PASSWORD, "family_phone": "call me"},
        {"username": "ahmad", "password": PASSWORD, "grade": 11},
    ],
)
async def test_an_invalid_registration_is_refused(client: AsyncClient, body: dict):
    answer = await client.post(STUDENTS, json=body, headers={"Idempotency-Key": str(uuid4())})

    assert answer.status_code == 422


async def test_registering_records_one_event_with_the_requests_trace_id(client: AsyncClient, db_session: AsyncSession):
    answer = await register(client)
    event = (await db_session.execute(select(LEDGER.outbox))).one()

    assert (event.event_type, event.record_id, event.record_version) == ("StudentRegistered", answer.json()["id"], 1)
    assert event.trace_id == answer.headers["X-Trace-Id"]


async def test_the_fourth_device_is_refused(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    csrf = await sign_in(client)

    answers = [await add_device(client, csrf, name) for name in ("Phone", "Tablet", "Laptop", "Another phone")]

    assert [answer.status_code for answer in answers] == [201, 201, 201, 409]
    assert answers[-1].json()["code"] == "device_limit_reached"
    listed = (await client.get(DEVICES)).json()
    assert listed["limit"] == 3
    assert [device["name"] for device in listed["devices"]] == ["Phone", "Tablet", "Laptop"]


async def test_each_sibling_has_their_own_three(client: AsyncClient):
    for username in ("ahmad_11", "omar_12"):
        await register(client, username, family_phone="+962790000000")
        csrf = await sign_in(client, username)
        assert [(await add_device(client, csrf)).status_code for _ in range(4)] == [201, 201, 201, 409]
        client.cookies.clear()


async def test_devices_registered_at_once_do_not_pass_the_limit(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    await register(client)
    csrf = await sign_in(client)

    answers = await asyncio.gather(*(add_device(client, csrf, f"Device {number}") for number in range(8)))

    assert sorted(answer.status_code for answer in answers) == [201] * 3 + [409] * 5
    assert await count(db_session, StudentDevice) == 3


async def test_a_device_needs_the_csrf_token(client: AsyncClient):
    await register(client)
    await sign_in(client)

    assert (await client.post(DEVICES, json={"name": "Phone"}, headers={"Idempotency-Key": str(uuid4())})).status_code == 403


async def test_a_staff_account_is_not_a_student(client: AsyncClient, test_user: dict):
    await client.post("/api/v1/auth/login", data={"username": test_user["username"], "password": test_user["password"]})
    answer = await client.get(f"{STUDENTS}me")

    assert (answer.status_code, answer.json()["code"]) == (404, "student_not_found")


async def test_a_repeated_operation_returns_the_stored_answer(client: AsyncClient, db_session: AsyncSession):
    operation = uuid4()
    first = await register(client, operation=operation)
    again = await register(client, operation=operation)

    assert (again.status_code, again.json()) == (201, first.json())
    assert "Idempotency-Replayed" not in first.headers
    assert again.headers["Idempotency-Replayed"] == "true"
    assert await count(db_session, Student) == 1
    assert await count(db_session, LEDGER.outbox) == 1


async def test_a_repeat_works_when_the_limit_is_already_reached(client: AsyncClient):
    """The answer to the third device was lost; asking again returns it rather than the refusal."""
    await register(client)
    csrf = await sign_in(client)
    operation = uuid4()
    await add_device(client, csrf, "Phone")
    await add_device(client, csrf, "Tablet")
    third = await add_device(client, csrf, "Laptop", operation)

    again = await add_device(client, csrf, "Laptop", operation)

    assert (again.status_code, again.json()) == (201, third.json())


async def test_an_operation_id_with_other_content_is_rejected(client: AsyncClient, db_session: AsyncSession):
    """D207, case 1."""
    operation = uuid4()
    await register(client, operation=operation)
    other = await register(client, "omar_12", operation=operation)

    assert (other.status_code, other.json()["code"]) == (409, "operation_id_conflict")
    assert await count(db_session, Student) == 1


async def test_the_same_request_sent_at_once_takes_effect_once(a_session_per_request: AsyncClient, db_session: AsyncSession):
    operation = uuid4()
    answers = await asyncio.gather(*(register(a_session_per_request, operation=operation) for _ in range(5)))

    assert {answer.status_code for answer in answers} == {201}
    assert len({answer.json()["id"] for answer in answers}) == 1
    assert await count(db_session, Student) == 1


async def test_one_students_operation_id_says_nothing_to_another(client: AsyncClient):
    operation = uuid4()
    names = []
    for username in ("ahmad_11", "omar_12"):
        await register(client, username)
        csrf = await sign_in(client, username)
        names.append((await add_device(client, csrf, f"Phone of {username}", operation)).json()["name"])
        client.cookies.clear()

    assert names == ["Phone of ahmad_11", "Phone of omar_12"]


@pytest.mark.parametrize(
    ("header", "code"), [({}, "operation_id_required"), ({"Idempotency-Key": "1"}, "operation_id_invalid")]
)
async def test_the_operation_id_is_required_and_is_a_uuid(client: AsyncClient, header: dict, code: str):
    answer = await client.post(STUDENTS, json={"username": "ahmad", "password": PASSWORD}, headers=header)

    assert (answer.status_code, answer.json()["code"]) == (400, code)


async def test_no_password_is_stored_with_the_operation(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    stored = (await db_session.execute(select(LEDGER.operations))).one()

    assert PASSWORD not in str(stored)
