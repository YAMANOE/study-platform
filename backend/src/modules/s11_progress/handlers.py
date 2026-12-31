"""What S11 receives (D200). An event says that something is there, and its owner is asked for what it is.

So neither the order of events nor a repeat changes the record: whichever comes first reads the present state.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.taskiq.deps import get_taskiq_session_factory
from ..common.events import EventEnvelope, handle_once
from ..s08_practice.evidence import practised_lesson
from ..s08_practice.evidence import read_evidence as read_help
from ..s09_exams.evidence import read_evidence as read_attempt
from .constants import EXAM_CONSUMER, HELP_CONSUMER, PRACTICE_CONSUMER
from .ledger import LEDGER
from .planner.evidence import lesson_practised
from .record import keep_attempt, keep_help


class EvidenceMissingError(Exception):
    """The owner has no such record. The event stays unsent, is tried again, and is set aside in the end."""


async def on_exam_scored(envelope: EventEnvelope) -> None:
    async def effect(db: AsyncSession) -> None:
        found = await read_attempt(db, uuid.UUID(envelope.record_id))
        if found is None:
            raise EvidenceMissingError(f"no submitted attempt {envelope.record_id}")
        await keep_attempt(db, found)

    async with get_taskiq_session_factory()() as db:
        await handle_once(db, LEDGER, EXAM_CONSUMER, envelope, effect)


async def on_help_opened(envelope: EventEnvelope) -> None:
    async def effect(db: AsyncSession) -> None:
        found = await read_help(db, uuid.UUID(envelope.record_id))
        if found is None:
            raise EvidenceMissingError(f"no opening {envelope.record_id}")
        await keep_help(db, found)

    async with get_taskiq_session_factory()() as db:
        await handle_once(db, LEDGER, HELP_CONSUMER, envelope, effect)


async def on_practice_scored(envelope: EventEnvelope) -> None:
    """For the plan alone: the record of single questions does not take practice in yet."""

    async def effect(db: AsyncSession) -> None:
        found = await practised_lesson(db, uuid.UUID(envelope.record_id))
        if found is None:
            raise EvidenceMissingError(f"no answered attempt {envelope.record_id}")
        await lesson_practised(db, *found)

    async with get_taskiq_session_factory()() as db:
        await handle_once(db, LEDGER, PRACTICE_CONSUMER, envelope, effect)
