"""The three tables that keep work from being lost or done twice (D200 contracts, D250).

Each module that writes gets its own three, in its own schema:

- ``outbox_event``: events to publish, written in the transaction that changed the record.
- ``processed_event``: events this module already handled, so a repeated delivery does nothing.
- ``operation``: results of modifying requests, so a repeated request does nothing.

One set per schema rather than one shared table, because a shared outbox would be a table every
module writes to, which D250 forbids.
"""

from dataclasses import dataclass

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Identity,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Table,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from ...infrastructure.database.session import Base


@dataclass(frozen=True)
class Ledger:
    """One module's outbox, inbox and operation tables."""

    schema: str
    outbox: Table
    inbox: Table
    operations: Table


def declare_ledger(schema: str, metadata: MetaData = Base.metadata) -> Ledger:
    """Declare the three tables in ``schema``. A module calls this once, in its ``ledger.py``."""
    outbox = Table(
        "outbox_event",
        metadata,
        Column("position", BigInteger, Identity(), primary_key=True),
        Column("event_id", Uuid, nullable=False, unique=True),
        Column("event_type", String(100), nullable=False),
        Column("contract_version", Integer, nullable=False),
        Column("record_id", String(64), nullable=False),
        Column("record_version", Integer, nullable=False),
        Column("occurred_at", DateTime(timezone=True), nullable=False),
        Column("trace_id", String(64), nullable=False),
        Column("sent_at", DateTime(timezone=True)),
        Column("attempts", Integer, nullable=False, server_default="0"),
        Column("last_error", Text),
        Column("quarantined_at", DateTime(timezone=True)),
        schema=schema,
    )
    Index(
        "ix_outbox_event_pending",
        outbox.c.position,
        postgresql_where=outbox.c.sent_at.is_(None) & outbox.c.quarantined_at.is_(None),
    )
    inbox = Table(
        "processed_event",
        metadata,
        Column("consumer", String(100), primary_key=True),
        Column("event_id", Uuid, primary_key=True),
        Column("processed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        schema=schema,
    )
    operations = Table(
        "operation",
        metadata,
        Column("actor", String(80), primary_key=True),
        Column("operation_id", Uuid, primary_key=True),
        Column("fingerprint", String(64), nullable=False),
        Column("status_code", SmallInteger),
        Column("response", JSONB),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        schema=schema,
    )

    return Ledger(schema=schema, outbox=outbox, inbox=inbox, operations=operations)
