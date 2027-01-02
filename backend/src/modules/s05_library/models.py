import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, SmallInteger, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.models import TimestampMixin
from ...infrastructure.database.session import Base
from . import SCHEMA
from .constants import (
    ACTIVITY_ID_MAX_LENGTH,
    BOOK_ID_MAX_LENGTH,
    CURRICULUM_VERSION_MAX_LENGTH,
    IMAGE_FILE_MAX_LENGTH,
    PRINTED_NUMBER_MAX_LENGTH,
    SHA256_LENGTH,
    TITLE_MAX_LENGTH,
    UNREVIEWED,
)


class BookEdition(Base, TimestampMixin):
    """One edition of a student book or a workbook, each with its own pages and numbering (D14, D45).

    An edition is one source file: another file is another edition, with an id of its own.
    """

    __tablename__ = "book_edition"
    __table_args__ = (
        CheckConstraint("kind IN ('student_book', 'workbook')", name="kind"),
        CheckConstraint("grade IN (11, 12)", name="grade"),
        CheckConstraint("semester IN (1, 2)", name="semester"),
        CheckConstraint("page_count > 0", name="page_count"),
        CheckConstraint(
            "(trial_first_page IS NULL) = (trial_last_page IS NULL) AND trial_first_page <= trial_last_page",
            name="trial_lesson",
        ),
        {"schema": SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH), primary_key=True)
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH))
    kind: Mapped[str] = mapped_column(String(20))
    grade: Mapped[int] = mapped_column(SmallInteger)
    semester: Mapped[int] = mapped_column(SmallInteger)
    source_file_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    page_count: Mapped[int]
    # Null until the ministry confirms which version each generation follows (D248, 01-Books.md).
    curriculum_version: Mapped[str | None] = mapped_column(String(CURRICULUM_VERSION_MAX_LENGTH), default=None)
    trial_first_page: Mapped[int | None] = mapped_column(default=None)
    """The sheets of the subject's trial lesson (D238), when it is in this book. The loader sets both."""
    trial_last_page: Mapped[int | None] = mapped_column(default=None)
    version: Mapped[int] = mapped_column(default=1)


class BookPage(Base, TimestampMixin):
    """One prepared page: a reference to the untouched original image, and beside it the interaction data (D45)."""

    __tablename__ = "book_page"
    __table_args__ = (
        CheckConstraint("pdf_page > 0", name="pdf_page"),
        CheckConstraint("review_status IN ('unreviewed', 'reviewed')", name="review_status"),
        {"schema": SCHEMA},
    )

    book_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.book_edition.id"), primary_key=True)
    pdf_page: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    """Order of the sheet in the PDF, starting at 1."""
    printed_page_number: Mapped[str | None] = mapped_column(String(PRINTED_NUMBER_MAX_LENGTH))
    image_file: Mapped[str] = mapped_column(String(IMAGE_FILE_MAX_LENGTH))
    """Relative to ``LIBRARY_STORAGE_DIR``."""
    image_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    image_width: Mapped[int]
    image_height: Mapped[int]
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)
    record_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    review_status: Mapped[str] = mapped_column(String(20), default=UNREVIEWED)
    version: Mapped[int] = mapped_column(default=1)


class TeacherGuide(Base, TimestampMixin):
    """An edition of a teacher's guide. It has tables of its own: what a student reads is ``BookEdition``, so no route
    that lists or shows books can show this one."""

    __tablename__ = "teacher_guide"
    __table_args__ = (
        CheckConstraint("grade IN (11, 12)", name="grade"),
        Index("ix_teacher_guide_subject", "title", "grade"),
        {"schema": SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH), primary_key=True)
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH))
    """The subject's, as in ``BookEdition``: it is what ties the two."""
    grade: Mapped[int] = mapped_column(SmallInteger)
    source_file_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))


class TeacherGuidePage(Base, TimestampMixin):
    """What a page of a teacher's guide says, in the form of ``BookPage.record``. No picture of it is kept."""

    __tablename__ = "teacher_guide_page"
    __table_args__ = (CheckConstraint("pdf_page > 0", name="pdf_page"), {"schema": SCHEMA})

    guide_id: Mapped[str] = mapped_column(ForeignKey(f"{SCHEMA}.teacher_guide.id"), primary_key=True)
    pdf_page: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    printed_page_number: Mapped[str | None] = mapped_column(String(PRINTED_NUMBER_MAX_LENGTH))
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(default=1)


class QuestionSolution(Base, TimestampMixin):
    """The solution of a question the book leaves unsolved, from the teacher's book or the platform (D97, D98)."""

    __tablename__ = "question_solution"
    __table_args__ = (
        ForeignKeyConstraint(["book_id", "pdf_page"], [f"{SCHEMA}.book_page.book_id", f"{SCHEMA}.book_page.pdf_page"]),
        Index("ix_question_solution_page", "book_id", "pdf_page"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), unique=True)
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    pdf_page: Mapped[int]
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    """A ``schemas.Solution``."""
    content_hash: Mapped[str] = mapped_column(String(SHA256_LENGTH))
    version: Mapped[int] = mapped_column(default=1)
