"""The panel: who may open it, the students it lists, and the record of what staff did (D150, D157, D161, D165)."""

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.permissions import all_permissions
from src.modules.s01_identity.role.models import RolePermission
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.user.models import User
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s16_admin.models import AdminAction
from tests.integration.entitlements.helpers import consented, hold, send
from tests.integration.rbac.test_user_permissions import _grant, _login
from tests.integration.skeleton.test_students import add_devices, register, sign_in

ADMIN = "/api/v1/admin"
STUDENTS = f"{ADMIN}/students"
ACTIONS = f"{ADMIN}/actions"
GRANTS = "/api/v1/entitlements/grants"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def test_staff_open_the_panel_and_nobody_else(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    assert (await client.get(f"{ADMIN}/me")).status_code == 401
    await register(client)
    await sign_in(client)
    student = await client.get(f"{ADMIN}/me")
    assert (student.status_code, student.json()["code"]) == (403, "not_staff")

    await _grant(db_session, test_user["id"], "support", "recovery.read")
    await _login(client, test_user)
    staff = (await client.get(f"{ADMIN}/me")).json()
    assert (staff["owner"], staff["permissions"]) == (False, ["recovery.read"])

    await _login(client, test_superuser)
    owner = (await client.get(f"{ADMIN}/me")).json()
    assert owner["owner"] and owner["permissions"] == sorted(all_permissions())


async def test_students_are_paged_filtered_and_found(
    client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]
):
    names = ["ahmad_11", "ahmad112", "omar_7", "lina_k", "rama_h"]
    ids = {name: (await register(client, name)).json()["id"] for name in names}
    await hold(db_session, ids["omar_7"], Plan.PLUS)
    await hold(db_session, ids["lina_k"], Plan.PRO, starts=5)
    await consented(db_session, ids["omar_7"])
    await add_devices(client, "Phone", "Laptop", username="omar_7")
    await _login(client, test_superuser)

    async def found(**query: Any) -> list[str]:
        return [one["username"] for one in (await client.get(STUDENTS, params=query)).json()["students"]]

    assert await found() == names[::-1]
    first = (await client.get(STUDENTS, params={"limit": 2})).json()
    assert await found(limit=2, before=first["next_before"]) == ["omar_7", "ahmad112"]
    assert (await client.get(STUDENTS, params={"limit": 5})).json()["next_before"] is None
    assert await found(username=" AHMAD") == ["ahmad112", "ahmad_11"]
    assert await found(username="ahmad_") == ["ahmad_11"], "an underscore is a letter here, not a wildcard"
    assert await found(plan="plus") == ["omar_7"]
    assert await found(plan="pro") == [], "a plan that has not started covers nobody"
    assert await found(plan="none", username="omar") == []
    assert len(await found(plan="none")) == 4
    grade = await db_session.scalar(select(Student.grade).limit(1))
    assert len(await found(grade=grade)) == 5 and await found(grade=23 - grade) == []

    omar = next(one for one in (await client.get(STUDENTS)).json()["students"] if one["username"] == "omar_7")
    assert (omar["plan"], omar["consent"], omar["device_count"]) == ("plus", "self", 2)
    assert omar["last_activity_at"] is not None


async def test_a_longer_page_takes_no_more_queries(
    client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]
):
    for number in range(6):
        await register(client, f"student_{number}")
    await _login(client, test_superuser)
    asked: list[str] = []
    engine = db_session.bind.sync_engine  # type: ignore[union-attr]
    event.listen(engine, "before_cursor_execute", lambda *call: asked.append(call[2]))

    counts = []
    for limit in (1, 6):
        asked.clear()
        assert (await client.get(STUDENTS, params={"limit": limit})).status_code == 200
        counts.append(len([one for one in asked if "student" in one or "entitlement" in one or "consent" in one]))
    assert counts[0] == counts[1] <= 5


async def test_one_student_as_staff_see_them(client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]):
    student_id = (await register(client)).json()["id"]
    await add_devices(client, "Phone", "Laptop")
    csrf = await _login(client, test_superuser)
    await send(
        client,
        GRANTS,
        {"student_id": student_id, "plan": "plus", "ends_at": "2099-01-01T00:00:00Z", "reason": "تجربة"},
        csrf,
    )

    answer = await client.get(f"{STUDENTS}/{student_id}")
    seen = answer.json()
    assert seen["username"] == "ahmad_11" and [one["name"] for one in seen["devices"]] == ["Laptop", "Phone"]
    assert seen["periods"][0]["reason"] == "تجربة"
    assert list(seen["staff_names"].values()) == [test_superuser["name"]]

    student = (await db_session.scalars(select(Student))).one()
    assert student.family_phone and student.family_phone not in answer.text
    assert seen["family_phone"] == f"•••• {student.family_phone[-4:]}"
    assert student.watermark_code not in answer.text, "only an owner leads it back to an account, from a report (D161)"
    assert (await client.get(f"{STUDENTS}/{uuid4()}")).status_code == 404

    looked = await db_session.execute(
        select(AdminAction.actor_id, AdminAction.target_id).where(AdminAction.action == "student.read")
    )
    assert [tuple(row) for row in looked] == [(str(test_superuser["id"]), student_id)], "who looked at whom (D150)"


async def test_a_student_is_a_number_to_everyone_but_the_owners(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    """Name, username, phone and email are the owners', until they put them in a role (D277)."""
    student_id = (await register(client)).json()["id"]
    await add_devices(client, "Ahmad's phone")
    student = (await db_session.scalars(select(Student))).one()
    name = (await db_session.scalars(select(User.name).where(User.id == student.account_id))).one()
    role = await _grant(db_session, test_user["id"], "support", "student.read", "admin_action.read")
    pages = (STUDENTS, f"{STUDENTS}/{student_id}", f"{ACTIONS}?student={student_id}")
    known = ("ahmad_11", name, "Ahmad's phone", str(student.family_phone)[-4:])

    await _login(client, test_superuser)
    line, seen, _ = [(await client.get(page)).json() for page in pages]
    assert (line["students"][0]["username"], line["students"][0]["name"]) == ("ahmad_11", name)
    assert (seen["username"], seen["name"]) == ("ahmad_11", name) and seen["family_phone"]

    await _login(client, test_user)
    for page in pages:
        answer = await client.get(page)
        assert answer.status_code == 200 and student_id in answer.text
        assert not [one for one in known if one in answer.text], page
    seen = (await client.get(pages[1])).json()
    assert [seen[field] for field in ("username", "name", "family_phone", "email")] == [None] * 4
    assert (await client.get(STUDENTS, params={"username": "ahmad"})).status_code == 403

    db_session.add(RolePermission(role_id=role.id, permission_name="student.identity"))
    await db_session.commit()
    assert (await client.get(pages[1])).json()["name"] == name


async def test_the_record_names_who_did_what_and_why(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    student_id = (await register(client)).json()["id"]
    await _grant(db_session, test_user["id"], "support", "recovery.read")
    csrf = await _login(client, test_user)
    asked = {"student_id": student_id, "plan": "plus", "ends_at": "2099-01-01T00:00:00Z", "reason": "تجربة"}
    assert (await send(client, GRANTS, asked, csrf)).status_code == 403
    assert (await client.get(ACTIONS)).status_code == 403

    csrf = await _login(client, test_superuser)
    operation = uuid4()
    for _ in range(2):
        granted = await send(client, GRANTS, asked, csrf, operation)
    await send(client, f"{GRANTS}/{granted.json()['id']}/revoke", {"reason": "انتهت"}, csrf)

    record = [one for one in (await client.get(ACTIONS)).json()["actions"] if one["action"] != "admin.sign_in"]
    assert [(one["action"], one["outcome"]) for one in record] == [
        ("entitlement.revoke", "done"),
        ("entitlement.grant", "done"),
        ("admin_action.read", "refused"),
        ("entitlement.grant", "refused"),
    ]
    assert [one["reason"] for one in record[:2]] == ["انتهت", "تجربة"]
    assert record[0]["target_name"] == "ahmad_11" and record[0]["actor_name"] == test_superuser["name"]

    async def found(**query: Any) -> int:
        return len((await client.get(ACTIONS, params=query)).json()["actions"])

    assert await found(student=student_id) == 2
    assert await found(outcome="refused") == 2
    assert await found(actor=test_user["id"]) == 3, "their sign-in, and the two refusals"
    assert await found(action=["entitlement.grant"]) == 2
    page = (await client.get(ACTIONS, params={"limit": 4})).json()
    assert await found(limit=4, before=page["next_before"]) == 2


async def test_a_student_turned_away_leaves_nothing(client: AsyncClient, db_session: AsyncSession):
    """Anyone can sign up: a record they could write to could be filled."""
    await register(client)
    await sign_in(client)
    assert (await client.get(STUDENTS)).status_code == 403
    assert await db_session.scalar(select(AdminAction.position)) is None


async def test_a_change_that_fails_leaves_no_record(
    client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]
):
    student_id = (await register(client)).json()["id"]
    csrf = await _login(client, test_superuser)
    asked = {"student_id": student_id, "plan": "plus", "ends_at": "2099-01-01T00:00:00Z", "reason": "x"}
    await send(client, GRANTS, asked, csrf)
    assert (await send(client, GRANTS, asked, csrf)).status_code == 409
    assert list(await db_session.scalars(select(AdminAction.action))) == ["admin.sign_in", "entitlement.grant"]


@pytest.mark.parametrize("change", ["UPDATE s16_admin.admin_action SET reason = 'x'", "DELETE FROM s16_admin.admin_action"])
async def test_the_database_keeps_every_row_as_written(
    client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any], change: str
):
    student_id = (await register(client)).json()["id"]
    csrf = await _login(client, test_superuser)
    await send(
        client, GRANTS, {"student_id": student_id, "plan": "pro", "ends_at": "2099-01-01T00:00:00Z", "reason": "x"}, csrf
    )
    with pytest.raises(DBAPIError, match="kept as they were written"):
        await db_session.execute(text(change))
    await db_session.rollback()


async def test_roles_and_accounts_are_in_the_record(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    csrf = {"X-CSRF-Token": await _login(client, test_superuser)}
    made = (await client.post("/api/v1/roles/", json={"name": "support"}, headers=csrf)).json()["id"]
    role = f"/api/v1/roles/{made}"
    await client.patch(role, json={"name": "help"}, headers=csrf)
    await client.put(f"{role}/permissions", json={"permissions": ["recovery.read"]}, headers=csrf)
    await client.post(f"{role}/users/{test_user['id']}", headers=csrf)
    await client.delete(f"{role}/users/{test_user['id']}", headers=csrf)
    await client.delete(role, headers=csrf)
    await client.patch(f"/api/v1/users/{test_user['username']}", json={"name": "Another Name"}, headers=csrf)
    await client.delete(f"/api/v1/users/{test_user['username']}", headers=csrf)
    await client.delete(f"/api/v1/users/db/{test_user['username']}", headers=csrf)

    found = await db_session.execute(
        select(AdminAction.action, AdminAction.target_kind, AdminAction.detail).order_by(AdminAction.position).offset(1)
    )
    assert [tuple(row) for row in found] == [
        ("role.create", "role", None),
        ("role.update", "role", "name"),
        ("role.update", "role", "permissions"),
        ("role.assign", "account", f"role {made}"),
        ("role.unassign", "account", f"role {made}"),
        ("role.delete", "role", None),
        ("user.update", "account", None),
        ("user.delete", "account", "closed"),
        ("user.delete", "account", "erased"),
    ]
