"""An event exists exactly when its change does, and takes effect once however often it arrives."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import fields

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.modules.common.events import EventEnvelope, dispatch_pending, handle_once, record_event
from src.modules.common.ledger import declare_ledger

metadata = MetaData()
OWNER = declare_ledger("t_owner", metadata)
RECEIVER = declare_ledger("t_receiver", metadata)
thing = Table("thing", metadata, Column("name", String, primary_key=True), schema="t_owner")
tally = Table("tally", metadata, Column("id", Integer, primary_key=True), Column("n", Integer), schema="t_receiver")

Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
async def sessions(test_db_engine: AsyncEngine) -> AsyncIterator[Sessions]:
    """Two modules' tables: one that owns a record, one that keeps a tally of its events."""
    async with test_db_engine.begin() as connection:
        for schema in ("t_owner", "t_receiver"):
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
        await connection.run_sync(metadata.create_all)
        await connection.execute(insert(tally).values(id=1, n=0))

    yield async_sessionmaker(test_db_engine, expire_on_commit=False)

    async with test_db_engine.begin() as connection:
        for schema in ("t_owner", "t_receiver"):
            await connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))


async def _change(sessions: Sessions, name: str = "one") -> EventEnvelope:
    async with sessions() as db, db.begin():
        await db.execute(insert(thing).values(name=name))
        return await record_event(db, OWNER, "ThingMade", record_id=name, record_version=1)


async def _value(sessions: Sessions, statement):
    async with sessions() as db:
        return await db.scalar(statement)


async def _count(sessions: Sessions, table: Table) -> int:
    return int(await _value(sessions, select(func.count()).select_from(table)))


async def _tallied(sessions: Sessions) -> int:
    return int(await _value(sessions, select(tally.c.n)))


def _counting(sessions: Sessions):
    """A receiver that adds one to its tally for each event it has not seen."""

    async def add_one(db: AsyncSession) -> None:
        await db.execute(update(tally).values(n=tally.c.n + 1))

    async def handler(envelope: EventEnvelope) -> None:
        async with sessions() as db:
            await handle_once(db, RECEIVER, "tally", envelope, add_one)

    return handler


def test_the_envelope_has_the_fields_the_contract_lists_and_no_others():
    assert [field.name for field in fields(EventEnvelope)] == [
        "event_id",
        "event_type",
        "contract_version",
        "record_id",
        "record_version",
        "occurred_at",
        "trace_id",
    ]


async def test_the_change_and_its_event_commit_together(sessions: Sessions):
    await _change(sessions)

    assert (await _count(sessions, thing), await _count(sessions, OWNER.outbox)) == (1, 1)


async def test_a_rollback_leaves_neither_the_change_nor_the_event(sessions: Sessions):
    with pytest.raises(RuntimeError):
        async with sessions() as db, db.begin():
            await db.execute(insert(thing).values(name="lost"))
            await record_event(db, OWNER, "ThingMade", record_id="lost", record_version=1)
            raise RuntimeError("the request failed")

    assert (await _count(sessions, thing), await _count(sessions, OWNER.outbox)) == (0, 0)


async def test_the_receiver_gets_the_envelope_that_was_recorded(sessions: Sessions):
    recorded = await _change(sessions)
    received = []

    async def handler(envelope: EventEnvelope) -> None:
        received.append(envelope)

    await dispatch_pending(sessions, OWNER, {"ThingMade": [handler]})

    assert received == [recorded]


async def test_dispatching_twice_sends_once(sessions: Sessions):
    await _change(sessions)
    handlers = {"ThingMade": [_counting(sessions)]}

    first = await dispatch_pending(sessions, OWNER, handlers)
    second = await dispatch_pending(sessions, OWNER, handlers)

    assert (first.sent, second.sent, await _tallied(sessions)) == (1, 0, 1)


async def test_a_crash_after_delivery_repeats_the_event_and_not_its_effect(sessions: Sessions):
    """The handler finished, and the process died before the event was marked sent."""
    await _change(sessions)
    count = _counting(sessions)
    deliveries = 0

    async def dies_the_first_time(envelope: EventEnvelope) -> None:
        nonlocal deliveries
        deliveries += 1
        await count(envelope)
        if deliveries == 1:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await dispatch_pending(sessions, OWNER, {"ThingMade": [dies_the_first_time]})
    report = await dispatch_pending(sessions, OWNER, {"ThingMade": [dies_the_first_time]})

    assert (deliveries, report.sent, await _tallied(sessions)) == (2, 1, 1)


async def test_two_dispatchers_at_once_do_not_double_the_effect(sessions: Sessions):
    for number in range(10):
        await _change(sessions, f"thing-{number}")
    handlers = {"ThingMade": [_counting(sessions)]}

    reports = await asyncio.gather(*(dispatch_pending(sessions, OWNER, handlers) for _ in range(2)))
    last = await dispatch_pending(sessions, OWNER, handlers)

    assert sum(report.sent for report in (*reports, last)) == 10
    assert await _tallied(sessions) == 10


async def test_the_inbox_ignores_a_repeat(sessions: Sessions):
    envelope = await _change(sessions)
    ran = 0

    async def effect(db: AsyncSession) -> None:
        nonlocal ran
        ran += 1

    async def receive(consumer: str) -> bool:
        async with sessions() as db:
            return await handle_once(db, RECEIVER, consumer, envelope, effect)

    assert [await receive("tally"), await receive("tally")] == [True, False]
    assert ran == 1
    assert await receive("another consumer") is True


async def test_a_failed_effect_is_not_marked_as_handled(sessions: Sessions):
    envelope = await _change(sessions)

    async def fails(db: AsyncSession) -> None:
        await db.execute(update(tally).values(n=99))
        raise RuntimeError

    with pytest.raises(RuntimeError):
        async with sessions() as db:
            await handle_once(db, RECEIVER, "tally", envelope, fails)

    assert (await _count(sessions, RECEIVER.inbox), await _tallied(sessions)) == (0, 0)


async def test_a_failing_event_is_retried_then_set_aside_and_blocks_no_other(sessions: Sessions):
    await _change(sessions, "bad")
    await _change(sessions, "good")

    async def refuses_bad(envelope: EventEnvelope) -> None:
        if envelope.record_id == "bad":
            raise ValueError("a message that names a student")

    handlers = {"ThingMade": [refuses_bad]}
    first = await dispatch_pending(sessions, OWNER, handlers, max_attempts=2)
    second = await dispatch_pending(sessions, OWNER, handlers, max_attempts=2)
    third = await dispatch_pending(sessions, OWNER, handlers, max_attempts=2)

    assert (first.sent, first.failed, first.quarantined) == (1, 1, 0)
    assert (second.sent, second.failed, second.quarantined) == (0, 1, 1)
    assert (third.sent, third.failed) == (0, 0)
    stored = await _value(sessions, select(OWNER.outbox.c.last_error).where(OWNER.outbox.c.record_id == "bad"))
    assert stored == "ValueError"
