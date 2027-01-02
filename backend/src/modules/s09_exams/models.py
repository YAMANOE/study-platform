import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.models import TimestampMixin
from ...infrastructure.database.session import Base
from . import SCHEMA
from .constants import EXAM_ID_MAX_LENGTH, OPTION_ID_MAX_LENGTH, QUESTION_ID_MAX_LENGTH

# ``student_id`` and ``device_id`` are S01's, and ``lesson_book_id`` is S05's. None is a foreign key: a module's tables
# stand alone (D250).


class Exam(Base, TimestampMixin):
    """What a student reads about an exam before starting it (D131)."""

    __tablename__ = "exam"
    __table_args__ = (
        CheckConstraint("kind IN ('lesson', 'unit')", name="kind"),
        CheckConstraint("review_status IN ('unreviewed', 'reviewed')", name="review_status"),
        CheckConstraint("duration_seconds > 0", name="duration_seconds"),
        CheckConstraint("(lesson_book_id IS NULL) = (lesson_first_page IS NULL)", name="lesson"),
        Index("ix_exam_lesson_book_id_lesson_first_page", "lesson_book_id", "lesson_first_page"),
        {"schema": SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(EXAM_ID_MAX_LENGTH), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(200))
    grade: Mapped[int]
    kind: Mapped[str] = mapped_column(String(10))
    scope: Mapped[str] = mapped_column(String(200))
    lesson_book_id: Mapped[str | None] = mapped_column(String(40))
    lesson_first_page: Mapped[int | None]
    lessons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    """A list of ``schemas.LessonRef``: the lessons it covers, as the release names them."""
    curriculum_version: Mapped[str | None] = mapped_column(String(200))
    duration_seconds: Mapped[int]
    counted_by_school: Mapped[bool]
    question_count: Mapped[int]
    total_marks: Mapped[int]
    review_status: Mapped[str] = mapped_column(String(10))
    content_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(default=1)
    """Of the paper and its key. An attempt keeps the one it started with."""


class ExamPaper(Base):
    """One version of the questions, as every student sees them. Never changed, and without the answers."""

    __tablename__ = "exam_paper"
    __table_args__ = {"schema": SCHEMA}

    exam_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.exam.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    """A list of ``schemas.PaperQuestion``."""


class ExamKey(Base):
    """The answers and solutions of that version. Apart from the paper, so that sending one never reads the other."""

    __tablename__ = "exam_key"
    __table_args__ = (
        ForeignKeyConstraint(["exam_id", "version"], [f"{SCHEMA}.exam_paper.exam_id", f"{SCHEMA}.exam_paper.version"]),
        {"schema": SCHEMA},
    )

    exam_id: Mapped[str] = mapped_column(String(EXAM_ID_MAX_LENGTH), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    questions: Mapped[dict[str, dict[str, Any]]] = mapped_column(JSONB)
    """A ``schemas.QuestionKey`` by question id."""


class Attempt(Base):
    """A student's one attempt at an exam. It is never started again, on any device (D130, D160)."""

    __tablename__ = "attempt"
    __table_args__ = (
        UniqueConstraint("student_id", "exam_id"),
        ForeignKeyConstraint(["exam_id", "paper_version"], [f"{SCHEMA}.exam_paper.exam_id", f"{SCHEMA}.exam_paper.version"]),
        CheckConstraint("state IN ('in_progress', 'submitted')", name="state"),
        Index("ix_attempt_check_at", "check_at", postgresql_where=text("state = 'in_progress'")),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    exam_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.exam.id"))
    paper_version: Mapped[int]
    device_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    """The one device that may answer (D160)."""
    state: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    """When the paper was made available: the clock starts here."""
    duration_seconds: Mapped[int]
    allowance_seconds: Mapped[int]
    last_contact_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    away: Mapped[bool]
    """The student left the page while still connected, so the silence that follows is no lost connection."""
    viewing: Mapped[str | None] = mapped_column(String(QUESTION_ID_MAX_LENGTH))
    last_presence_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    check_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    """The time cannot have run out before this moment. It only says when to look."""
    version: Mapped[int] = mapped_column(default=1)


class Outage(Base):
    """A time the student's connection was lost, from the last contact to the next (D130)."""

    __tablename__ = "outage"
    __table_args__ = (CheckConstraint("ended_at > started_at", name="ended_at"), {"schema": SCHEMA})

    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.attempt.id"), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PlatformFault(Base):
    """A proven fault of the platform. It stops every running clock for its whole length (D130)."""

    __tablename__ = "platform_fault"
    __table_args__ = (
        CheckConstraint("ended_at > started_at", name="ended_at"),
        # Two at once would leave nobody knowing which one to close.
        Index("uq_platform_fault_open", text("(ended_at IS NULL)"), unique=True, postgresql_where=text("ended_at IS NULL")),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(300))
    recorded_by: Mapped[str] = mapped_column(String(80))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Answer(Base):
    """What is under one question now: the last confirmed choice (D133), and the student's mark to come back to it."""

    __tablename__ = "answer"
    __table_args__ = (CheckConstraint("(option_id IS NULL) = (saved_at IS NULL)", name="saved_at"), {"schema": SCHEMA})

    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.attempt.id"), primary_key=True)
    question_id: Mapped[str] = mapped_column(String(QUESTION_ID_MAX_LENGTH), primary_key=True)
    option_id: Mapped[str | None] = mapped_column(String(OPTION_ID_MAX_LENGTH), default=None)
    sequence: Mapped[int] = mapped_column(default=0)
    """Of the choice stored. One that is not greater is an old one arriving late (D212)."""
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    marked: Mapped[bool] = mapped_column(default=False)
    spent_ms: Mapped[int] = mapped_column(default=0)
    """How long the question was on the screen of a connected device (D134)."""


class AnswerChange(Base):
    """Every confirmed choice, in order. Never changed: it is the proof behind ``Answer`` and the changes of D134."""

    __tablename__ = "answer_change"
    __table_args__ = {"schema": SCHEMA}

    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.attempt.id"), primary_key=True)
    question_id: Mapped[str] = mapped_column(String(QUESTION_ID_MAX_LENGTH), primary_key=True)
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    option_id: Mapped[str] = mapped_column(String(OPTION_ID_MAX_LENGTH))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Submission(Base):
    """The one receipt of an attempt, with its score. The key makes a second one impossible (D130)."""

    __tablename__ = "submission"
    __table_args__ = (
        UniqueConstraint("receipt_id"),
        CheckConstraint("submitted_by IN ('student', 'time')", name="submitted_by"),
        {"schema": SCHEMA},
    )

    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.attempt.id"), primary_key=True)
    receipt_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_by: Mapped[str] = mapped_column(String(10))
    answered: Mapped[int]
    correct: Mapped[int]
    score: Mapped[int]
