"""The question S11 asks S08: whose opening is this? One id, plain data, and nothing written."""

from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s08_practice.evidence import read_evidence
from src.modules.s08_practice.models import HelpOpening
from tests.integration.library.conftest import shelf  # noqa: F401
from tests.integration.practice.test_api import Student
from tests.integration.practice.test_lesson_flow import QUESTION, ask, student  # noqa: F401

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def test_an_opening_by_its_id(student: Student, db_session: AsyncSession, test_db_engine):  # noqa: F811
    assert (await ask(student, 1)).status_code == 200
    row = (await db_session.scalars(select(HelpOpening))).one()
    said: list[str] = []
    event.listen(test_db_engine.sync_engine, "before_cursor_execute", lambda *a: said.append(a[2]))
    event.listen(test_db_engine.sync_engine, "commit", lambda *a: said.append("COMMIT"))

    async with async_sessionmaker(test_db_engine)() as db:
        found = await read_evidence(db, row.id)
        missing = await read_evidence(db, uuid4())

    assert found is not None
    assert (found.student_id, found.activity_id, found.help, found.opened_at) == (
        row.student_id,
        QUESTION,
        "hint_1",
        row.opened_at,
    )
    assert missing is None
    assert len(said) == 2 and all(one.startswith("SELECT") for one in said)
