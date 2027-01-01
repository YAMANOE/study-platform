import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.models import TimestampMixin
from ...infrastructure.database.session import Base
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, BOOK_ID_MAX_LENGTH
from ..s06_content_prep.question_content import QUESTION_ID_MAX_LENGTH
from . import SCHEMA

# ``student_id`` is S01's and ``activity_id`` is S05's. Neither is a foreign key: a module's tables stand alone (D250).


class ExplanationPosition(Base):
    """Where a student stopped in one version of an activity's explanation (D228).

    The furthest point reached is a fact of its own, and neither says anything about mastery.
    """

    __tablename__ = "explanation_position"
    __table_args__ = (
        CheckConstraint("position_ms >= 0", name="position_ms"),
        CheckConstraint("furthest_ms >= position_ms", name="furthest_ms"),
        CheckConstraint("step_index >= 0", name="step_index"),
        {"schema": SCHEMA},
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), primary_key=True)
    explanation_version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    position_ms: Mapped[int]
    furthest_ms: Mapped[int]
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


class QuestionHints(Base, TimestampMixin):
    """The two prepared hints of a question the book leaves unsolved (D96)."""

    __tablename__ = "question_hints"
    __table_args__ = {"schema": SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), unique=True)
    content: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    """A ``schemas.PreparedHints``."""
    content_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(default=1)


class HelpOpening(Base):
    """The first time a student opened a hint or a solution. Opening it is no proof of weakness (D100)."""

    __tablename__ = "help_opening"
    __table_args__ = (
        UniqueConstraint("student_id", "activity_id", "help"),
        CheckConstraint("help IN ('hint_1', 'hint_2', 'solution')", name="help"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    help: Mapped[str] = mapped_column(String(10))
    content_version: Mapped[int]
    """Of the hints or the solution, as they were when opened."""
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BookPlace(Base):
    """Where a student stopped in one book. Each book has its own (D54)."""

    __tablename__ = "book_place"
    __table_args__ = (
        CheckConstraint("pdf_page > 0", name="pdf_page"),
        CheckConstraint("view IN ('question', 'explanation', 'sheet')", name="view"),
        CheckConstraint("(activity_id IS NULL) = (view IS NULL)", name="activity_and_view"),
        {"schema": SCHEMA},
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH), primary_key=True)
    pdf_page: Mapped[int]
    activity_id: Mapped[str | None] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    """The question that was open on the page, or whose explanation or sheet filled the screen (D121)."""
    view: Mapped[str | None] = mapped_column(String(20))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BankAttempt(Base):
    """One time a student was given a question of the platform's own bank, and what came of it.

    It names the version they were given, so what they answered stays readable after a repair (D114). The first answer is
    kept apart from the later ones, and help apart from both (D241).
    """

    __tablename__ = "bank_attempt"
    __table_args__ = (
        CheckConstraint("asked_as IN ('practice', 'similar')", name="asked_as"),
        CheckConstraint("tries >= 0 AND (tries = 0) = (first_option IS NULL)", name="tries"),
        CheckConstraint("(first_option IS NULL) = (first_correct IS NULL)", name="first"),
        CheckConstraint("first_answered_at IS NULL OR first_option IS NOT NULL", name="first_answered_at"),
        CheckConstraint("(first_option IS NULL) = (last_option IS NULL)", name="last"),
        CheckConstraint("solved_at IS NULL OR tries > 0", name="solved"),
        CheckConstraint("finished_at IS NOT NULL OR (solved_at IS NULL AND solution_opened_at IS NULL)", name="finished"),
        # Giving the same question again while it is open is giving the same attempt.
        Index("uq_bank_attempt_open", "student_id", "question_id", unique=True, postgresql_where=text("finished_at IS NULL")),
        Index("ix_bank_attempt_question", "student_id", "question_id"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    question_id: Mapped[str] = mapped_column(String(QUESTION_ID_MAX_LENGTH))
    question_version: Mapped[int]
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    """The question named like an activity of its page. The help the student opens is kept under it, in ``help_opening``."""
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    lesson_first_page: Mapped[int]
    asked_as: Mapped[str] = mapped_column(String(10))
    given_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    touched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int] = mapped_column(default=0)
    first_option: Mapped[str | None] = mapped_column(String(1), default=None)
    first_correct: Mapped[bool | None] = mapped_column(default=None)
    first_with_hints: Mapped[int] = mapped_column(default=0)
    """How many hints were open at the first answer."""
    first_answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    """The day the question counts on. Null for an answer from before 0019 whose event is gone, and then it counts on none."""
    last_option: Mapped[str | None] = mapped_column(String(1), default=None)
    solved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    solved_with_hints: Mapped[int | None] = mapped_column(default=None)
    solution_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    """Solved, its solution opened, or taken from the student because the question was withdrawn."""
    version: Mapped[int] = mapped_column(default=1)


class StudentActivity(Base):
    """That a student did something on a page on a day. Written by ``activity.record`` alone.

    No text, no answer and no result: where those are kept, they have their own rows.
    """

    __tablename__ = "student_activity"
    __table_args__ = (
        CheckConstraint("pdf_page > 0", name="pdf_page"),
        CheckConstraint("act IN ('page_opened', 'explanation_watched', 'sheet_saved', 'question_answered')", name="act"),
        # What the count of a day reads, and what deletes an old one.
        Index("ix_student_activity_day", "day", "student_id", "act"),
        {"schema": SCHEMA},
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH), primary_key=True)
    pdf_page: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    """For a question of the bank, the page its lesson starts on."""
    act: Mapped[str] = mapped_column(String(20), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    """In Jordan."""
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudentLesson(Base):
    """When a student started a lesson and completed it, worked out from ``student_activity`` and kept after it."""

    __tablename__ = "student_lesson"
    __table_args__ = (
        CheckConstraint("completed_on >= started_on", name="completed_on"),
        Index("ix_student_lesson_started_on", "started_on"),
        Index("ix_student_lesson_completed_on", "completed_on", postgresql_where=text("completed_on IS NOT NULL")),
        {"schema": SCHEMA},
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH), primary_key=True)
    first_page: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    rule_version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    """``activity.LESSON_RULE`` when it was worked out."""
    started_on: Mapped[date]
    completed_on: Mapped[date | None] = mapped_column(default=None)
