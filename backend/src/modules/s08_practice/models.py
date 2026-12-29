import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH
from . import SCHEMA

# ``student_id`` is S01's and ``activity_id`` is S05's. Neither is a foreign key: a module's tables stand alone (D250).


class ExplanationPosition(Base):
    """Where a student stopped in one version of an activity's explanation (D228).

    Only the place to return to. The furthest point watched and mastery are other facts, kept elsewhere.
    """

    __tablename__ = "explanation_position"
    __table_args__ = (
        CheckConstraint("position_ms >= 0", name="position_ms"),
        CheckConstraint("step_index >= 0", name="step_index"),
        {"schema": SCHEMA},
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), primary_key=True)
    explanation_version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    position_ms: Mapped[int]
    step_index: Mapped[int]
    client_sequence: Mapped[int] = mapped_column(BigInteger)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Sheet(Base):
    """The student's own work on one activity: the MathLab sheet (D104)."""

    __tablename__ = "sheet"
    __table_args__ = (
        UniqueConstraint("student_id", "activity_id"),
        CheckConstraint("revision > 0", name="revision"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    """A ``schemas.SheetContent``."""
    revision: Mapped[int]
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)


class ArchivedSheet(Base):
    """Work put away when another sheet took its place: «حلّ لحالك» keeps the last draft apart (D180). Never deleted."""

    __tablename__ = "archived_sheet"
    # Going back and forth between two sheets puts the same work away many times. It stays one row.
    __table_args__ = (UniqueConstraint("sheet_id", "content_hash"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    sheet_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.sheet.id"))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    """The last time it was put away."""
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    """The last time it became the sheet again. Later than ``archived_at`` while the student goes on from it."""


class RejectedSheetCopy(Base):
    """Work that arrived on an old revision. Kept beside the sheet, so a conflict loses neither (D109)."""

    __tablename__ = "rejected_sheet_copy"
    # The same work refused again, by a retry or the next autosave, is one copy.
    __table_args__ = (UniqueConstraint("sheet_id", "content_hash"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    sheet_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.sheet.id"))
    base_revision: Mapped[int]
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    rejected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
