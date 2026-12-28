"""Events between modules: record with the change, deliver at least once, take effect once."""

import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Row, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...infrastructure.logging import get_logger
from ...infrastructure.logging.config import generate_correlation_id, get_correlation_id
from .ledger import Ledger

logger = get_logger()

MAX_DELIVERY_ATTEMPTS = 10
"""Failed deliveries before an event is set aside for a person to look at."""


@dataclass(frozen=True)
class EventEnvelope:
    """What travels between modules: these seven fields and nothing else (27-Services.md, D200).

    It carries no content. A receiver that needs the record asks the owning module for it, so
    exam answers, voice or payment data never pass through a queue.
    """

    event_id: uuid.UUID
    event_type: str
    contract_version: int
    record_id: str
    record_version: int
    occurred_at: datetime
    trace_id: str


EventHandler = Callable[[EventEnvelope], Awaitable[None]]


async def record_event(
    db: AsyncSession,
    ledger: Ledger,
    event_type: str,
    *,
    record_id: uuid.UUID | str,
    record_version: int,
    contract_version: int = 1,
) -> EventEnvelope:
    """Write an event in the caller's open transaction. It exists only if the change commits."""
    envelope = EventEnvelope(
        event_id=uuid.uuid4(),
        event_type=event_type,
        contract_version=contract_version,
        record_id=str(record_id),
        record_version=record_version,
        occurred_at=datetime.now(UTC),
        trace_id=get_correlation_id() or generate_correlation_id(),
    )
    await db.execute(insert(ledger.outbox).values(**vars(envelope)))

    return envelope


async def handle_once(
    db: AsyncSession,
    ledger: Ledger,
    consumer: str,
    envelope: EventEnvelope,
    effect: Callable[[AsyncSession], Awaitable[None]],
) -> bool:
    """Run ``effect`` for this event unless ``consumer`` already handled it, and commit.

    ``ledger`` is the receiver's own. The mark and the effect share one transaction, so a crash
    leaves both or neither. Returns whether the effect ran.
    """
    try:
        marked = await db.execute(
            postgres_insert(ledger.inbox)
            .values(consumer=consumer, event_id=envelope.event_id)
            .on_conflict_do_nothing()
            .returning(ledger.inbox.c.event_id)
        )
        if marked.first() is None:
            await db.rollback()
            return False

        await effect(db)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    return True


@dataclass
class DispatchReport:
    """What one run did."""

    sent: int = 0
    failed: int = 0
    quarantined: int = 0


async def dispatch_pending(
    sessions: async_sessionmaker[AsyncSession],
    ledger: Ledger,
    handlers: Mapping[str, Sequence[EventHandler]],
    *,
    limit: int = 500,
    max_attempts: int = MAX_DELIVERY_ATTEMPTS,
) -> DispatchReport:
    """Hand unsent events to their handlers in order, and mark each one sent.

    Each event has its own transaction, and its row stays locked while it is delivered, so two
    dispatchers never work on one event at a time. A crash after a handler ran and before the
    mark is committed delivers the event again: that is what ``handle_once`` is for.
    """
    report = DispatchReport()
    position = 0

    for _ in range(limit):
        async with sessions() as db, db.begin():
            row = await _next_pending(db, ledger, after=position)
            if row is None:
                break

            position = row.position
            await _deliver(db, ledger, handlers, row, max_attempts, report)

    return report


async def _next_pending(db: AsyncSession, ledger: Ledger, *, after: int) -> Row | None:
    outbox = ledger.outbox
    found = await db.execute(
        select(outbox)
        .where(outbox.c.sent_at.is_(None), outbox.c.quarantined_at.is_(None), outbox.c.position > after)
        .order_by(outbox.c.position)
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    return found.first()


async def _deliver(
    db: AsyncSession,
    ledger: Ledger,
    handlers: Mapping[str, Sequence[EventHandler]],
    row: Row,
    max_attempts: int,
    report: DispatchReport,
) -> None:
    outbox = ledger.outbox
    envelope = EventEnvelope(**{name: getattr(row, name) for name in EventEnvelope.__dataclass_fields__})
    values: dict[str, object] = {"attempts": row.attempts + 1}

    try:
        for handler in handlers.get(envelope.event_type, ()):
            await handler(envelope)
    except Exception as error:
        # The type alone: an error's message can quote a student's data.
        values["last_error"] = type(error).__name__
        report.failed += 1
        if row.attempts + 1 >= max_attempts:
            values["quarantined_at"] = func.now()
            report.quarantined += 1
        logger.error(
            f"Event {envelope.event_id} ({envelope.event_type}) of {ledger.schema} failed, "
            f"attempt {row.attempts + 1}: {type(error).__name__}"
        )
    else:
        values["sent_at"] = func.now()
        report.sent += 1

    await db.execute(update(outbox).where(outbox.c.position == row.position).values(**values))
