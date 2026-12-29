import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from .. import SCHEMA
from ..user.constants import USERNAME_MAX_LENGTH


class RecoveryCode(Base):
    """The one code in force for a student. A new one takes its place, and the old one is worth nothing (D159)."""

    __tablename__ = "recovery_code"
    __table_args__ = ({"schema": SCHEMA},)

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"), primary_key=True)
    code_digest: Mapped[str] = mapped_column(String(64))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)


class RecoveryRequest(Base):
    """Someone who lost both ways in asks for a check of whose account it is (D158, D165).

    It names what the person typed, true or not. ``student_id`` is the account the person who approved it chose.
    """

    __tablename__ = "recovery_request"
    __table_args__ = (
        CheckConstraint("state IN ('open', 'referred', 'approved', 'refused', 'completed')", name="state"),
        CheckConstraint(
            "(state IN ('approved', 'completed')) = (student_id IS NOT NULL AND approved_until IS NOT NULL)", name="approval"
        ),
        CheckConstraint("(state = 'completed') = (completed_at IS NOT NULL)", name="completion"),
        Index("ix_recovery_request_state_asked_at", "state", "asked_at"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(USERNAME_MAX_LENGTH))
    statement: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(10))
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
    student_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"), default=None)
    approved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    version: Mapped[int] = mapped_column(default=1)


class RecoveryDecision(Base):
    """One decision on a request, who took it and on what. Rows are only added: this is the audit record."""

    __tablename__ = "recovery_decision"
    __table_args__ = (CheckConstraint("decision IN ('approve', 'refuse', 'refer')", name="decision"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.recovery_request.id"), index=True)
    decision: Mapped[str] = mapped_column(String(10))
    basis: Mapped[str | None] = mapped_column(String(30))
    evidence: Mapped[list[str]] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.user.id"))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
