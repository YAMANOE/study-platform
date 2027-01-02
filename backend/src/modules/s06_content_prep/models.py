import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, BOOK_ID_MAX_LENGTH, SHA256_LENGTH
from . import SCHEMA
from .question_content import (
    IDEA_ID_MAX_LENGTH,
    IDEA_NAME_MAX_LENGTH,
    LABEL_MAX_LENGTH,
    QUESTION_ID_MAX_LENGTH,
    RUN_NAME_MAX_LENGTH,
)

# ``book_id``, the pages and the element ids are S05's names. None is a foreign key: a module's tables stand alone (D250).


class GenerationRun(Base):
    """One file of generated questions, as it was taken in."""

    __tablename__ = "generation_run"
    __table_args__ = {"schema": SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    """The operation id of the load."""
    name: Mapped[str] = mapped_column(String(RUN_NAME_MAX_LENGTH))
    file_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)


class GeneratedQuestion(Base):
    """A question of the platform's own bank (D72). What it says is in its versions."""

    __tablename__ = "generated_question"
    __table_args__ = {"schema": SCHEMA}

    id: Mapped[str] = mapped_column(String(QUESTION_ID_MAX_LENGTH), primary_key=True)
    latest_version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)


class GeneratedQuestionVersion(Base):
    """What a question said, and where it stood, in one version (D172).

    A repair is another version, and this one stays. Only its words go, when a verse or a hadith is found among them.
    """

    __tablename__ = "generated_question_version"
    __table_args__ = (
        CheckConstraint("version > 0", name="version"),
        CheckConstraint("path IN (0, 1, 2)", name="path"),
        CheckConstraint("content IS NOT NULL OR protected_place IS NOT NULL", name="content_or_place"),
        Index("ix_generated_question_version_lesson", "book_id", "lesson_first_page"),
        {"schema": SCHEMA},
    )

    question_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.generated_question.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.generation_run.id"))
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    """The question named as the library names what is on a page, so that help and progress keep it as they keep those."""
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    lesson_first_page: Mapped[int]
    """The sheet its lesson starts on, as the library names a lesson."""
    pages: Mapped[list[int]] = mapped_column(JSONB)
    """The sheets it rests on."""
    elements: Mapped[list[str]] = mapped_column(JSONB)
    """What on those sheets proves the answer, where the generator named it. Ids, never the words."""
    path: Mapped[int] = mapped_column(SmallInteger)
    """0 for the teacher's sequence, 1 for deeper additions (D118), 2 for the mixed papers at the end."""
    position: Mapped[int]
    """Its place in that sequence (D66)."""
    pattern_ids: Mapped[list[str]] = mapped_column(JSONB)
    """Places in the reference bank whose depth it follows. Pointers: no word of the bank is stored (D06). Empty for a
    skill the bank lacks (D70)."""
    skill: Mapped[str] = mapped_column(String(LABEL_MAX_LENGTH))
    difficulty: Mapped[str] = mapped_column(String(LABEL_MAX_LENGTH))
    """The generator's estimate (D77)."""
    needs_diacritics: Mapped[bool]
    """Its options differ by diacritics alone, so a font that drops one breaks it."""
    content: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    """A ``question_content.QuestionContent``. Null when its words held a verse or a hadith: they are not kept."""
    protected_place: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    """A ``question_content.ProtectedPlace``: where the page shows the verse or the hadith it depends on."""
    repair: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    """What the generator says it repaired in this version."""
    content_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)


class Idea(Base):
    """One idea of a lesson: what a student masters or not, across questions with other numbers (D75, D140).

    The id never changes and no row goes: what students did is kept by it. Two that turn out to be one are joined with
    ``merged_into``.
    """

    __tablename__ = "idea"
    __table_args__ = (
        CheckConstraint("state IN ('proposed', 'confirmed')", name="state"),
        CheckConstraint("merged_into <> id", name="merged_into"),
        Index("ix_idea_lesson", "book_id", "lesson_first_page"),
        {"schema": SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(IDEA_ID_MAX_LENGTH), primary_key=True)
    """«MT11_SE1/p008/i3»: the book, the sheet its lesson starts on, and a number."""
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    lesson_first_page: Mapped[int]
    position: Mapped[int]
    """Its place among the lesson's ideas, as the book goes."""
    name: Mapped[str] = mapped_column(String(IDEA_NAME_MAX_LENGTH))
    covers: Mapped[str] = mapped_column(Text)
    """What belongs to it and what does not, for whoever places a question."""
    pages: Mapped[list[int]] = mapped_column(JSONB)
    """The sheets the book explains it on."""
    state: Mapped[str] = mapped_column(String(10))
    merged_into: Mapped[str | None] = mapped_column(ForeignKey(f"{SCHEMA}.idea.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)


class QuestionIdea(Base):
    """An idea that a question is about. Of the question and not of a version: a repair keeps it."""

    __tablename__ = "question_idea"
    __table_args__ = (
        Index("uq_question_idea_main", "question_id", unique=True, postgresql_where=text("main")),
        Index("ix_question_idea_idea_id", "idea_id"),
        {"schema": SCHEMA},
    )

    question_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.generated_question.id"), primary_key=True)
    idea_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.idea.id"), primary_key=True)
    main: Mapped[bool]
    """One is. The others are what else the question needs."""
    files_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    """Of the two agents' files that put it here."""
