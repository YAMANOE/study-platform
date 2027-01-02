import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, SmallInteger, String, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from ...s05_library.constants import ACTIVITY_ID_MAX_LENGTH, BOOK_ID_MAX_LENGTH
from .. import SCHEMA


class PlanSetting(Base):
    """What the student said of their time: free hours, limits, protected times, exams, and where to begin (D143, D144)."""

    __tablename__ = "plan_setting"
    __table_args__ = {"schema": SCHEMA}

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    """``schemas.PlanSettings``."""
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)


class PlanRound(Base):
    """One time the student applied a plan of the planner. Kept so that all of it can be taken back at once (D143)."""

    __tablename__ = "plan_round"
    __table_args__ = (UniqueConstraint("student_id", "number"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    number: Mapped[int]
    """1 for the student's first plan. The last one is the only one that can be taken back."""
    first_day: Mapped[date] = mapped_column(Date)
    last_day: Mapped[date] = mapped_column(Date)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    version: Mapped[int] = mapped_column(default=1)


class PlanTask(Base):
    """One thing to study, at a place in a book (D54, D55). ``day`` and ``start_minute`` are Jordan's wall clock."""

    __tablename__ = "plan_task"
    __table_args__ = (
        CheckConstraint("origin IN ('student', 'planner')", name="origin"),
        CheckConstraint("start_minute IS NULL OR day IS NOT NULL", name="start"),
        CheckConstraint("start_minute IS NULL OR (start_minute >= 0 AND start_minute + minutes <= 1440)", name="hours"),
        CheckConstraint("minutes BETWEEN 5 AND 240", name="minutes"),
        CheckConstraint("NOT pinned OR start_minute IS NOT NULL", name="pinned"),
        CheckConstraint("last_page >= page", name="pages"),
        CheckConstraint("(done_at IS NULL) = (done_by IS NULL)", name="done"),
        Index("ix_plan_task_student_day", "student_id", "day"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    origin: Mapped[str] = mapped_column(String(10))
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    page: Mapped[int]
    last_page: Mapped[int]
    minutes: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lesson_first_page: Mapped[int | None] = mapped_column(default=None)
    """Null for a page that is in no lesson."""
    activity_id: Mapped[str | None] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), default=None)
    day: Mapped[date | None] = mapped_column(Date, default=None)
    start_minute: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    pinned: Mapped[bool] = mapped_column(default=False)
    """Fixed by the student: the planner never moves it (D143)."""
    reason: Mapped[str | None] = mapped_column(String(20), default=None)
    """Why the planner chose it. Null for the student's own."""
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    """Opened from the plan, or practised on. Neither completes it (D144)."""
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    done_by: Mapped[str | None] = mapped_column(String(10), default=None)
    moved_from_day: Mapped[date | None] = mapped_column(Date, default=None)
    moved_from_start: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    """Where it stood before its last move, so that what became of a missed task can be told (D233)."""
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), default=None)
    """The task before the student's last change: what «تراجع» brings back. Once."""
    round_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.plan_round.id"), default=None)
    """The plan that made it."""
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.plan_round.id"), default=None)
    """The plan that took it away."""
    version: Mapped[int] = mapped_column(default=1)
