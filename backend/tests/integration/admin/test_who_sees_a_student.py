"""A student's name, phone and email are for the two owners alone (D277). To a role with every permission they are a number."""

import json
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.permissions import all_permissions
from src.interfaces.main import app
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.user.models import User
from tests.integration.entitlements.helpers import send
from tests.integration.rbac.test_user_permissions import _grant, _login
from tests.integration.skeleton.test_students import add_devices, register

API = "/api/v1"
USERNAME, NAME, EMAIL = "zafran_11", "زعفران", "zafran@hidden.example"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


def shown(answer: Response, phone: str) -> list[str]:
    """Which of them the answer holds, whole or in part."""
    marks = {"username": [USERNAME], "name": [NAME], "phone": [phone, phone[-9:], "••••"], "email": [EMAIL, "•••@"]}
    said = json.dumps(answer.json(), ensure_ascii=False)

    return [field for field, parts in marks.items() if any(part in said for part in parts)]


async def test_no_route_says_who_a_student_is_to_anyone_but_an_owner(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    student_id = (await register(client, USERNAME, name=NAME)).json()["id"]
    await add_devices(client, f"جهاز {NAME}", username=USERNAME)
    student = (await db_session.scalars(select(Student))).one()
    account_id, phone = student.account_id, str(student.family_phone)
    await db_session.execute(update(User).where(User.id == account_id).values(email=EMAIL, email_verified=True))
    await db_session.commit()
    asked = {"username": USERNAME, "statement": f"أنا {NAME}، رقمي {phone}"}
    assert (await client.post(f"{API}/recovery/requests", json=asked, headers={"Idempotency-Key": str(uuid4())})).is_success

    csrf = await _login(client, test_superuser)
    code = {"username": USERNAME, "plan": "plus", "transfer_ref": "CQ-1"}
    assert shown(await send(client, f"{API}/activation-codes", code, csrf), phone) == ["username"]
    role = await _grant(db_session, test_user["id"], "everything", *all_permissions())
    known = {"student_id": student_id, "user_id": account_id, "username": USERNAME, "role_id": role.id}

    async def walk() -> tuple[set[str], dict[str, list[str]]]:
        answered, found = set(), {}
        for path, routes in app.openapi()["paths"].items():
            if "get" not in routes:
                continue
            filled = path
            for one in routes["get"].get("parameters", []):
                if one["in"] == "path":
                    filled = filled.replace(f"{{{one['name']}}}", str(known.get(one["name"], uuid4())))
            answer = await client.get(filled)
            if answer.headers.get("content-type", "").startswith("application/json"):
                answered |= {path} if answer.is_success else set()
                if fields := shown(answer, phone):
                    found[path] = fields
        return answered, found

    _, to_owner = await walk()
    assert {field for fields in to_owner.values() for field in fields} == {"username", "name", "phone", "email"}

    csrf = await _login(client, test_user)
    answered, to_staff = await walk()
    assert to_staff == {}
    students = f"{API}/admin/students"
    assert answered >= {
        students,
        f"{students}/{{student_id}}",
        f"{API}/admin/actions",
        f"{API}/activation-codes",
        f"{API}/recovery/requests",
        f"{API}/entitlements/students/{{student_id}}",
        f"{API}/users/",
    }, "the walk was let in where the names are"
    assert (await client.get(f"{API}/users/{USERNAME}")).status_code == 404

    # What changes something answers with the same records.
    request_id = (await client.get(f"{API}/recovery/requests")).json()["requests"][0]["id"]
    referred = await send(
        client, f"{API}/recovery/requests/{request_id}/decide", {"decision": "refer", "reason": f"اسمه {NAME}"}, csrf
    )
    issued = await send(client, f"{API}/activation-codes", {**code, "transfer_ref": "CQ-2"}, csrf)
    revoked = await send(client, f"{API}/activation-codes/{issued.json()['id']}/revoke", {"reason": "x"}, csrf)
    for answer in (referred, issued, revoked):
        assert answer.is_success and shown(answer, phone) == []
