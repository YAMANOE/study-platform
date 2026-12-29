import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, BOOK_ID_MAX_LENGTH
from ..s09_exams.constants import EXAM_ID_MAX_LENGTH, QUESTION_ID_MAX_LENGTH
from . import SCHEMA
from .constants import CAUSE_MAX_LENGTH

# ``student_id``, ``attempt_id``, ``opening_id`` and the ids of books and exams belong to other modules. None is a foreign
# key: a module's tables stand alone (D250). No question, option or solution is copied here: S09 is asked for them.


class ExamRecord(Base):
    """One submitted exam on the student's record, as S09 last gave it."""

    __tablename__ = "exam_record"
    __table_args__ = (
        CheckConstraint("(lesson_book_id IS NULL) = (lesson_first_page IS NULL)", name="lesson"),
        Index("ix_exam_record_student_id", "student_id"),
        {"schema": SCHEMA},
    )

    attempt_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    version: Mapped[int]
    """Of the attempt when it was read. An older one never replaces it."""
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    exam_id: Mapped[str] = mapped_column(String(EXAM_ID_MAX_LENGTH))
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(200))
    grade: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))
    scope: Mapped[str] = mapped_column(String(200))
    lesson_book_id: Mapped[str | None] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    lesson_first_page: Mapped[int | None]
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    score: Mapped[int]
    total_marks: Mapped[int]


class Evidence(Base):
    """What one question of an attempt shows about the idea it asks about (D140)."""

    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint("outcome IN ('correct', 'wrong', 'blank')", name="outcome"),
        CheckConstraint("cause IS NULL OR outcome = 'wrong'", name="cause"),
        {"schema": SCHEMA},
    )

    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.exam_record.attempt_id"), primary_key=True)
    question_id: Mapped[str] = mapped_column(String(QUESTION_ID_MAX_LENGTH), primary_key=True)
    position: Mapped[int]
    outcome: Mapped[str] = mapped_column(String(10))
    idea: Mapped[str | None] = mapped_column(String(200))
    """As the content names it. Null when it names none, and then nothing is guessed."""
    content_hash: Mapped[str] = mapped_column(String(64))
    spent_ms: Mapped[int]
    cause: Mapped[str | None] = mapped_column(String(CAUSE_MAX_LENGTH))
    """The first mistake the attempt proves (D106, D140). An option alone proves none, so for an exam it stays null."""


class HelpRecord(Base):
    """The first time a student opened a hint or a solution. No proof of weakness (D100), nor of mastery (D140)."""

    __tablename__ = "help_record"
    __table_args__ = (Index("ix_help_record_student_id", "student_id"), {"schema": SCHEMA})

    opening_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    help: Mapped[str] = mapped_column(String(10))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CardWork(Base):
    """What the student did to a card of «دفتر أخطائي» (D141).

    The card itself is worked out from the evidence each time, so events in any order give the same notebook. A
    correction that takes a mistake away takes its card too, and the student's words stay here.
    """

    __tablename__ = "card_work"
    __table_args__ = {"schema": SCHEMA}

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    card_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    version: Mapped[int] = mapped_column(default=1)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    noted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    """The last time the student took it back from «راجعتها»."""
