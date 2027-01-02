import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from . import SCHEMA


class ModelCall(Base):
    """One call to a model: what it cost and how it ended (D200). Never what was asked or answered."""

    __tablename__ = "model_call"
    __table_args__ = (
        CheckConstraint("state IN ('started', 'succeeded', 'failed')", name="state"),
        CheckConstraint("(state = 'started') = (ended_at IS NULL)", name="ended"),
        Index("ix_model_call_task_started_at", "task", "started_at"),
        Index("ix_model_call_student_started_at", "student_id", "started_at"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    task: Mapped[str] = mapped_column(String(40))
    student_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    operation_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    adapter: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    trace_id: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    estimated_micros: Mapped[int] = mapped_column(BigInteger)
    """Millionths of a US dollar, the most this call may cost. It counts until the real cost is known."""
    state: Mapped[str] = mapped_column(String(10), default="started")
    first_text_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    input_tokens: Mapped[int | None] = mapped_column(default=None)
    output_tokens: Mapped[int | None] = mapped_column(default=None)
    cost_micros: Mapped[int | None] = mapped_column(BigInteger, default=None)
    """``None`` when the provider never said: then the estimate stands."""
    error: Mapped[str | None] = mapped_column(String(40), default=None)


class TaskControl(Base):
    """The owners' stop for one task. No row means it runs."""

    __tablename__ = "task_control"
    __table_args__ = ({"schema": SCHEMA},)

    task: Mapped[str] = mapped_column(String(40), primary_key=True)
    stopped: Mapped[bool]
    reason: Mapped[str] = mapped_column(String(300))
    changed_by: Mapped[int]
    """An account of S01."""
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)
