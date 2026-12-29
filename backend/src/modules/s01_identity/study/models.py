import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from .. import SCHEMA


class ActiveStudy(Base):
    """The one device a student studies on now (D160). One row for each student, so there cannot be two."""

    __tablename__ = "active_study"
    __table_args__ = ({"schema": SCHEMA},)

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"), primary_key=True)
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.student_device.id"))
    """Null once that device is removed: the next one to study takes the place."""
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed: Mapped[bool] = mapped_column(default=False)
    """Whether the password was typed when study came to this device. An exam under way asks for it (D160)."""
    version: Mapped[int] = mapped_column(default=1)
    """Grows with every change of device. A move names the one it saw, so of two at once one is refused."""


class StudyMove(Base):
    """One move of study between two devices, kept to notice unusual switching. The devices may be gone since."""

    __tablename__ = "study_move"
    __table_args__ = (Index("ix_study_move_student_id_moved_at", "student_id", "moved_at"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"))
    from_device_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    to_device_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    confirmed: Mapped[bool]
    moved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
