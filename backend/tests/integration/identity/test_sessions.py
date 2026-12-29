"""Where a student is signed in, and ending it from afar once the password is typed (D160)."""

import pytest
from httpx import AsyncClient

from src.infrastructure.auth.setup import auth
from tests.integration.entitlements.helpers import said
from tests.integration.identity.helpers import DEVICES, ME, PHONE_AGENT, SESSIONS, signed_in
from tests.integration.skeleton.test_students import PASSWORD, register

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def test_the_list_names_the_device_and_the_session_in_use(client: AsyncClient):
    await register(client)
    laptop, phone = await signed_in(client), await signed_in(client, agent=PHONE_AGENT)
    await laptop.post(DEVICES, {"name": "اللابتوب"})

    listed = (await phone.get(SESSIONS)).json()["sessions"]

    assert [(one["device_name"], one["current"], one["device_id"] is not None) for one in listed] == [
        ("هاتف، Chrome Mobile", True, False),
        ("اللابتوب", False, True),
    ]
    assert set(listed[0]) == {
        "id",
        "device_id",
        "device_name",
        "signed_in_at",
        "last_activity_at",
        "current",
        "studying",
    }
    assert phone.cookies["session_id"] not in str(listed)


async def test_ending_one_leaves_the_others_and_the_device(client: AsyncClient):
    await register(client)
    lost, tablet, phone = [await signed_in(client) for _ in range(3)]
    await lost.post(DEVICES, {"name": "هاتف ضائع"})
    lost_id = next(one["id"] for one in (await phone.get(SESSIONS)).json()["sessions"] if one["device_id"])

    ended = await phone.post(f"{SESSIONS}/{lost_id}/end", {"password": PASSWORD})

    assert (ended.status_code, ended.json()) == (200, {"sessions_ended": 1, "current": False})
    assert (await lost.get(ME)).status_code == 401
    assert (await tablet.get(ME)).status_code == (await phone.get(ME)).status_code == 200
    assert len((await phone.get(DEVICES)).json()["devices"]) == 1
    assert said(await phone.post(f"{SESSIONS}/{lost_id}/end", {"password": PASSWORD})) == (404, "session_not_found")


async def test_ending_all_the_others_keeps_the_one_in_use(client: AsyncClient):
    await register(client)
    others, phone = [await signed_in(client) for _ in range(2)], await signed_in(client)

    ended = await phone.post(f"{SESSIONS}/end-others", {"password": PASSWORD})

    assert ended.json() == {"sessions_ended": 2, "current": False}
    assert [(await other.get(ME)).status_code for other in others] == [401, 401]
    assert (await phone.get(ME)).status_code == 200


async def test_ending_the_one_in_use_signs_out(client: AsyncClient):
    await register(client)
    phone = await signed_in(client)
    own = (await phone.get(SESSIONS)).json()["sessions"][0]["id"]

    assert (await phone.post(f"{SESSIONS}/{own}/end", {"password": PASSWORD})).json()["current"] is True
    assert "session_id" not in phone.cookies


async def test_an_open_session_is_not_enough_to_end_another(client: AsyncClient):
    """A sibling at the open tablet cannot, by the student's routes or by the base's."""
    await register(client)
    phone, tablet = await signed_in(client), await signed_in(client)
    phone_id = next(one["id"] for one in (await tablet.get(SESSIONS)).json()["sessions"] if not one["current"])

    answers = [
        await tablet.post(f"{SESSIONS}/{phone_id}/end", {"password": "a guess"}),
        await tablet.post(f"{SESSIONS}/end-others", {"password": "a guess"}),
        await tablet.post("/api/v1/auth/logout-all"),
        await tablet.send("DELETE", f"/api/v1/auth/sessions/{phone_id}"),
    ]

    assert [said(answer) for answer in answers] == [(403, "password_incorrect")] * 2 + [(403, "password_required")] * 2
    assert (await phone.get(ME)).status_code == 200


async def test_a_student_cannot_end_a_siblings_session(client: AsyncClient):
    await register(client)
    await register(client, "omar_12")
    ahmad, omar = await signed_in(client), await signed_in(client, "omar_12")
    his = (await omar.get(SESSIONS)).json()["sessions"][0]["id"]

    assert said(await ahmad.post(f"{SESSIONS}/{his}/end", {"password": PASSWORD})) == (404, "session_not_found")
    await ahmad.post(f"{SESSIONS}/end-others", {"password": PASSWORD})
    assert (await omar.get(ME)).status_code == 200


async def test_a_failing_session_store_is_not_taken_for_success(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    await register(client)
    phone = await signed_in(client)

    async def unreachable(user_id):
        raise ConnectionError("session store down")

    with monkeypatch.context() as down:
        down.setattr(auth.sessions.storage, "get_user_sessions", unreachable)
        assert (await phone.post(f"{SESSIONS}/end-others", {"password": PASSWORD})).status_code == 500
