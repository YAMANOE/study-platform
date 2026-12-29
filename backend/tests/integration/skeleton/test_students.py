"""Student accounts over HTTP: registration, the session, devices and the operation id (D157, D160, D207)."""

import asyncio
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.setup import auth
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.student import service
from src.modules.s01_identity.student.models import Student, StudentDevice
from src.modules.s01_identity.user.models import User
from tests.fixtures.accounts import reset_password_budget

PASSWORD = "Passw0rd!x"
STUDENTS = "/api/v1/students/"
DEVICES = "/api/v1/students/me/devices"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def register(client: AsyncClient, username: str = "ahmad_11", operation: UUID | str | None = None, **more) -> Response:
    return await client.post(
        STUDENTS,
        json={"username": username, "password": PASSWORD, "name": "أحمد", "grade": 11, **more},
        headers={"Idempotency-Key": str(operation or uuid4())},
    )


async def sign_in(client: AsyncClient, username: str = "ahmad_11") -> str:
    """Sign in and answer the CSRF token."""
    answer = await client.post("/api/v1/auth/login", data={"username": username, "password": PASSWORD})
    assert answer.status_code == 200, answer.text
    # The limiter lives in this process, and account ids start again in every test.
    await reset_password_budget(answer.json()["id"])

    return str(answer.json()["csrf_token"])


async def add_device(client: AsyncClient, csrf: str, name: str = "Phone", operation: UUID | None = None) -> Response:
    headers = {"X-CSRF-Token": csrf, "Idempotency-Key": str(operation or uuid4())}

    return await client.post(DEVICES, json={"name": name}, headers=headers)


async def add_devices(client: AsyncClient, *names: str, username: str = "ahmad_11") -> tuple[str, list[Response]]:
    """Register each name from a browser of its own. Answers the last one's CSRF token, and every answer."""
    csrf, answers = "", []
    for name in names:
        client.cookies.clear()
        csrf = await sign_in(client, username)
        answers.append(await add_device(client, csrf, name))

    return csrf, answers


async def remove_device(
    client: AsyncClient, csrf: str, device_id: str, password: str = PASSWORD, operation: UUID | None = None
) -> Response:
    headers = {"X-CSRF-Token": csrf, "Idempotency-Key": str(operation or uuid4())}

    return await client.post(f"{DEVICES}/{device_id}/remove", json={"password": password}, headers=headers)


async def rename(client: AsyncClient, csrf: str, **more) -> Response:
    """Change the username, with the password typed again."""
    headers = {"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())}
    body = {"username": "ahmad_12", "password": PASSWORD, **more}

    return await client.patch("/api/v1/users/ahmad_11", json=body, headers=headers)


async def count(db: AsyncSession, what) -> int:
    return await db.scalar(select(func.count()).select_from(what)) or 0


async def test_register_sign_in_me_sign_out(client: AsyncClient):
    registered = await register(client)
    assert registered.status_code == 201
    assert set(registered.json()) == {
        "id",
        "username",
        "name",
        "grade",
        "track",
        "family_phone",
        "watermark_code",
        "created_at",
    }
    assert (registered.json()["name"], registered.json()["grade"], registered.json()["track"]) == ("أحمد", 11, None)
    UUID(registered.json()["id"])
    assert (await client.get(f"{STUDENTS}me")).status_code == 401

    csrf = await sign_in(client)
    me = await client.get(f"{STUDENTS}me")
    assert (me.status_code, me.json()) == (200, registered.json())

    assert (await client.post("/api/v1/auth/logout")).status_code == 403
    assert (await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})).status_code == 200
    assert (await client.get(f"{STUDENTS}me")).status_code == 401


async def test_each_account_has_a_watermark_code_that_stays(client: AsyncClient):
    """D123: a code of the account's own that says nothing about it."""
    first = (await register(client, family_phone="+962790000000")).json()
    second = (await register(client, "omar_12", family_phone="+962790000000")).json()
    csrf = await sign_in(client)
    await rename(client, csrf)

    assert (await client.get(f"{STUDENTS}me")).json()["watermark_code"] == first["watermark_code"]
    assert first["watermark_code"] != second["watermark_code"]
    assert re.fullmatch(r"ط-[0-9]{7}", first["watermark_code"])


async def test_a_watermark_code_already_taken_is_drawn_again(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    codes = iter(["ط-0000001", "ط-0000001", "ط-0000001", "ط-0000002"])
    monkeypatch.setattr(service, "new_watermark_code", lambda: next(codes))

    answers = [await register(client), await register(client, "omar_12")]

    assert [answer.status_code for answer in answers] == [201, 201]
    assert [answer.json()["watermark_code"] for answer in answers] == ["ط-0000001", "ط-0000002"]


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

    renamed = await rename(client, csrf)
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
        {"username": "Ahmad"},
        {"password": "short77"},
        {"password": None},
        {"password": "ahmad_11"},
        {"password": "AHMAD_11"},
        {"family_phone": "call me"},
        {"name": None},
        {"name": "   "},
        {"name": "a" * 31},
        {"grade": None},
        {"grade": 10},
        {"grade": "11"},
        {"track": " "},
        {"plan": "Pro"},
    ],
)
async def test_an_invalid_registration_is_refused(client: AsyncClient, body: dict, db_session: AsyncSession):
    assert (await register(client, **{"username": "ahmad_11", **body})).status_code == 422
    assert await count(db_session, User) == 0


@pytest.mark.parametrize("password", ["password", "12345678", "ahmad_111", "كلمةسهلة"])
async def test_eight_characters_are_enough(client: AsyncClient, password: str):
    assert (await register(client, password=password)).status_code == 201


async def test_a_new_password_cannot_be_the_username_either(client: AsyncClient):
    await register(client)
    csrf = await sign_in(client)

    refused = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "ahmad_11"},
        headers={"X-CSRF-Token": csrf},
    )

    assert refused.status_code == 422


async def test_a_track_is_kept_as_written(client: AsyncClient):
    answer = await register(client, grade=12, name="  عمر  ", track="نص حر")

    assert (answer.json()["grade"], answer.json()["name"], answer.json()["track"]) == (12, "عمر", "نص حر")


async def test_registering_records_one_event_with_the_requests_trace_id(client: AsyncClient, db_session: AsyncSession):
    answer = await register(client)
    event = (await db_session.execute(select(LEDGER.outbox))).one()

    assert (event.event_type, event.record_id, event.record_version) == ("StudentRegistered", answer.json()["id"], 1)
    assert event.trace_id == answer.headers["X-Trace-Id"]


async def test_the_fourth_device_is_refused(client: AsyncClient, db_session: AsyncSession):
    await register(client)

    _, answers = await add_devices(client, "Phone", "Tablet", "Laptop", "Another phone")

    assert [answer.status_code for answer in answers] == [201, 201, 201, 409]
    assert answers[-1].json()["code"] == "device_limit_reached"
    listed = (await client.get(DEVICES)).json()
    assert listed["limit"] == 3
    assert [device["name"] for device in listed["devices"]] == ["Phone", "Tablet", "Laptop"]


async def test_each_sibling_has_their_own_three(client: AsyncClient):
    for username in ("ahmad_11", "omar_12"):
        await register(client, username, family_phone="+962790000000")
        _, answers = await add_devices(client, "1", "2", "3", "4", username=username)
        assert [answer.status_code for answer in answers] == [201, 201, 201, 409]


async def test_devices_registered_at_once_do_not_pass_the_limit(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    await register(client)
    browsers = []
    for _ in range(5):
        client.cookies.clear()
        csrf = await sign_in(client)
        browsers.append((csrf, f"session_id={client.cookies['session_id']}"))
    client.cookies.clear()

    def add(csrf: str, cookie: str):
        headers = {"X-CSRF-Token": csrf, "Cookie": cookie, "Idempotency-Key": str(uuid4())}
        return client.post(DEVICES, json={"name": "Phone"}, headers=headers)

    answers = await asyncio.gather(*(add(*browser) for browser in browsers))

    assert sorted(answer.status_code for answer in answers) == [201] * 3 + [409] * 2
    assert await count(db_session, StudentDevice) == 3


async def test_the_same_browser_is_one_device_across_sign_ins(client: AsyncClient):
    await register(client)
    csrf = await sign_in(client)
    added = await add_device(client, csrf)
    await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})

    csrf = await sign_in(client)
    again = await add_device(client, csrf, "The same phone")
    listed = (await client.get(DEVICES)).json()["devices"]

    assert (again.status_code, again.json()["code"]) == (409, "device_already_registered")
    assert [(device["id"], device["current"]) for device in listed] == [(added.json()["id"], True)]


async def test_the_list_says_which_device_is_current(client: AsyncClient):
    await register(client)
    await add_devices(client, "Phone", "Tablet")

    listed = (await client.get(DEVICES)).json()["devices"]
    assert [(device["name"], device["current"]) for device in listed] == [("Phone", False), ("Tablet", True)]

    client.cookies.clear()
    await sign_in(client)
    listed = (await client.get(DEVICES)).json()["devices"]
    assert [device["current"] for device in listed] == [False, False]


async def test_using_a_device_updates_its_last_activity_and_no_others(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    await add_devices(client, "Phone", "Tablet")
    long_ago = datetime.now(UTC) - timedelta(days=2)
    await db_session.execute(update(StudentDevice).values(last_activity_at=long_ago))
    await db_session.commit()

    await client.get(f"{STUDENTS}me")
    phone, tablet = (await client.get(DEVICES)).json()["devices"]

    assert datetime.fromisoformat(phone["last_activity_at"]) == long_ago
    assert datetime.now(UTC) - datetime.fromisoformat(tablet["last_activity_at"]) < timedelta(minutes=1)


async def test_siblings_on_one_tablet_have_unlinked_devices(client: AsyncClient, db_session: AsyncSession):
    """D157: the same browser, and nothing stored says so."""
    for username in ("ahmad_11", "omar_12"):
        await register(client, username)
        csrf = await sign_in(client, username)
        assert (await add_device(client, csrf, "Tablet")).status_code == 201
        assert len((await client.get(DEVICES)).json()["devices"]) == 1

    assert len(set((await db_session.scalars(select(StudentDevice.browser_key))).all())) == 2


async def test_removing_a_device_ends_its_session_and_leaves_the_others(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    await add_devices(client, "Lost phone")
    lost = client.cookies["session_id"]
    csrf, added = await add_devices(client, "Laptop")
    lost_id = (await client.get(DEVICES)).json()["devices"][0]["id"]

    removed = await remove_device(client, csrf, lost_id)

    assert (removed.status_code, removed.json()) == (200, {"id": lost_id, "sessions_ended": 1, "current": False})
    listed = (await client.get(DEVICES)).json()["devices"]
    assert [device["id"] for device in listed] == [added[0].json()["id"]]
    client.cookies.clear()
    assert (await client.get(f"{STUDENTS}me", headers={"Cookie": f"session_id={lost}"})).status_code == 401
    events = (await db_session.execute(select(LEDGER.outbox.c.event_type, LEDGER.outbox.c.record_id))).all()
    assert ("DeviceRemoved", lost_id) in [tuple(event) for event in events]


async def test_removing_the_device_in_use_signs_out(client: AsyncClient):
    await register(client)
    csrf, added = await add_devices(client, "Phone")

    removed = await remove_device(client, csrf, added[0].json()["id"])

    assert (removed.status_code, removed.json()["current"]) == (200, True)
    assert "session_id" not in client.cookies
    assert (await client.get(f"{STUDENTS}me")).status_code == 401


async def test_a_wrong_password_removes_nothing(client: AsyncClient):
    await register(client)
    csrf, added = await add_devices(client, "Phone")

    refused = await remove_device(client, csrf, added[0].json()["id"], password="not it at all")

    assert (refused.status_code, refused.json()["code"]) == (403, "password_incorrect")
    assert len((await client.get(DEVICES)).json()["devices"]) == 1


async def test_guessing_the_password_is_stopped(client: AsyncClient):
    await register(client)
    csrf, added = await add_devices(client, "Phone")

    answers = [await remove_device(client, csrf, added[0].json()["id"], password=f"guess {n}") for n in range(6)]

    assert [answer.status_code for answer in answers] == [403] * 5 + [429]


async def test_a_device_of_another_student_is_not_found(client: AsyncClient, db_session: AsyncSession):
    await register(client, "omar_12")
    _, added = await add_devices(client, "Phone", username="omar_12")
    await register(client)
    client.cookies.clear()
    csrf = await sign_in(client)

    refused = await remove_device(client, csrf, added[0].json()["id"])

    assert (refused.status_code, refused.json()["code"]) == (404, "device_not_found")
    assert await count(db_session, StudentDevice) == 1


async def test_a_fourth_device_replaces_one_the_student_picks(client: AsyncClient):
    await register(client)
    csrf, answers = await add_devices(client, "Old phone", "Tablet", "Laptop", "New phone")
    assert (answers[-1].status_code, answers[-1].json()["code"]) == (409, "device_limit_reached")
    assert "Remove one" in answers[-1].json()["detail"]

    assert (await remove_device(client, csrf, answers[0].json()["id"])).status_code == 200
    assert (await add_device(client, csrf, "New phone")).status_code == 201

    names = [device["name"] for device in (await client.get(DEVICES)).json()["devices"]]
    assert names == ["Tablet", "Laptop", "New phone"]


async def test_a_repeated_removal_returns_the_stored_answer(client: AsyncClient):
    await register(client)
    csrf, answers = await add_devices(client, "Phone", "Tablet")
    operation, phone, tablet = uuid4(), answers[0].json()["id"], answers[1].json()["id"]

    first = await remove_device(client, csrf, phone, operation=operation)
    again = await remove_device(client, csrf, phone, operation=operation)
    other = await remove_device(client, csrf, tablet, operation=operation)

    assert (again.status_code, again.json()) == (200, first.json())
    assert again.headers["Idempotency-Replayed"] == "true"
    assert (other.status_code, other.json()["code"]) == (409, "operation_id_conflict")
    assert [device["id"] for device in (await client.get(DEVICES)).json()["devices"]] == [tablet]


async def test_a_device_stays_when_its_sessions_cannot_be_ended(client: AsyncClient, monkeypatch):
    """A removed device that is still signed in is what must not happen."""
    await register(client)
    csrf, answers = await add_devices(client, "Phone", "Tablet")

    async def unreachable(user_id):
        raise ConnectionError("session store down")

    with monkeypatch.context() as down:
        down.setattr(auth.sessions.storage, "get_user_sessions", unreachable)
        failed = await remove_device(client, csrf, answers[0].json()["id"])

    assert failed.status_code == 500
    assert len((await client.get(DEVICES)).json()["devices"]) == 2


async def test_a_session_that_names_no_browser_cannot_register_a_device(client: AsyncClient):
    await register(client)
    csrf = await sign_in(client)
    await auth.sessions.modify_session(client.cookies["session_id"], lambda session: session.metadata.pop("browser"))

    refused = await add_device(client, csrf)

    assert (refused.status_code, refused.json()["code"]) == (403, "sign_in_again")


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
    await add_devices(client, "Phone", "Tablet")
    client.cookies.clear()
    csrf = await sign_in(client)
    operation = uuid4()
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
    answer = await client.post(
        STUDENTS, json={"username": "ahmad", "password": PASSWORD, "name": "أحمد", "grade": 11}, headers=header
    )

    assert (answer.status_code, answer.json()["code"]) == (400, code)


async def test_no_password_is_stored_with_the_operation(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    stored = (await db_session.execute(select(LEDGER.operations))).one()

    assert PASSWORD not in str(stored)
