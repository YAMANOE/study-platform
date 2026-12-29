"""The question S11 asks S09: whose attempt is this, and what does it show? One id, plain data, and nothing written."""

from dataclasses import asdict
from uuid import UUID, uuid4

from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s09_exams.evidence import read_evidence
from src.modules.s09_exams.ledger import LEDGER
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, question


async def test_nothing_before_the_submission_or_for_an_unknown_id(phone: Seat, db_session: AsyncSession):
    await phone.start()
    await phone.choose("q1", "a")

    assert await read_evidence(db_session, UUID(phone.attempt)) is None
    assert await read_evidence(db_session, uuid4()) is None


async def test_it_agrees_with_the_result_and_gives_no_answer_away(phone: Seat, db_session: AsyncSession):
    await phone.start()
    for number, option in ((1, "a"), (2, "a"), (3, "c")):
        await phone.choose(f"q{number}", option)
    await phone.submit()
    result = (await phone.result()).json()
    me = (await phone.client.get("/api/v1/students/me")).json()

    found = await read_evidence(db_session, UUID(phone.attempt))

    assert found is not None
    assert (str(found.student_id), found.exam_id, found.score, found.total_marks) == (me["id"], "TEST-1", 2, 4)
    assert [(one.question_id, one.position, one.outcome, one.idea) for one in found.questions] == [
        (one["id"], number, one["outcome"], one["idea"]) for number, one in enumerate(result["questions"], start=1)
    ]
    assert "SOLUTION" not in repr(asdict(found)) and "WHY" not in repr(asdict(found))


async def test_the_same_question_on_another_paper_has_the_same_hash(phone: Seat, publish: Publish, db_session: AsyncSession):
    await publish(id="TEST-2", questions=[question(2, "b"), question(9, "a")])
    hashes = []
    for exam in ("TEST-1", "TEST-2"):
        await phone.start(exam)
        await phone.submit()
        found = await read_evidence(db_session, UUID(phone.attempt))
        assert found is not None
        hashes.append([one.content_hash for one in found.questions])

    assert hashes[0][1] == hashes[1][0]
    assert len({*hashes[0], *hashes[1]}) == 5


async def test_it_only_reads(phone: Seat, test_db_engine):
    await phone.start()
    await phone.submit()
    said: list[str] = []
    event.listen(test_db_engine.sync_engine, "before_cursor_execute", lambda *a: said.append(a[2]))
    event.listen(test_db_engine.sync_engine, "commit", lambda *a: said.append("COMMIT"))
    async with async_sessionmaker(test_db_engine)() as db:
        before = await db.scalar(select(func.count()).select_from(LEDGER.outbox))
        said.clear()
        await read_evidence(db, UUID(phone.attempt))
        assert said and all(one.startswith("SELECT") and "FOR UPDATE" not in one for one in said)
        assert await db.scalar(select(func.count()).select_from(LEDGER.outbox)) == before
