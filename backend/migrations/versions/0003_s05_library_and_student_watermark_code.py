"""s05 library and student watermark code

Students who registered before this get a random code here, as new ones do in the service.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-29 01:38:19.207632

"""

import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "book_edition",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("grade", sa.SmallInteger(), nullable=False),
        sa.Column("semester", sa.SmallInteger(), nullable=False),
        sa.Column("source_file_hash", sa.String(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("curriculum_version", sa.String(length=40), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('student_book', 'workbook')", name=op.f("ck_book_edition_kind")),
        sa.CheckConstraint("grade IN (11, 12)", name=op.f("ck_book_edition_grade")),
        sa.CheckConstraint("page_count > 0", name=op.f("ck_book_edition_page_count")),
        sa.CheckConstraint("semester IN (1, 2)", name=op.f("ck_book_edition_semester")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_book_edition")),
        schema="s05_library",
    )
    op.create_table(
        "operation",
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("actor", "operation_id", name=op.f("pk_operation")),
        schema="s05_library",
    )
    op.create_table(
        "outbox_event",
        sa.Column("position", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("contract_version", sa.Integer(), nullable=False),
        sa.Column("record_id", sa.String(length=64), nullable=False),
        sa.Column("record_version", sa.Integer(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("quarantined_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("position", name=op.f("pk_outbox_event")),
        sa.UniqueConstraint("event_id", name=op.f("uq_outbox_event_event_id")),
        schema="s05_library",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s05_library",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s05_library",
    )
    op.create_table(
        "book_page",
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("pdf_page", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("printed_page_number", sa.String(length=20), nullable=True),
        sa.Column("image_file", sa.String(length=100), nullable=False),
        sa.Column("image_hash", sa.String(length=64), nullable=False),
        sa.Column("image_width", sa.Integer(), nullable=False),
        sa.Column("image_height", sa.Integer(), nullable=False),
        sa.Column("record", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("record_hash", sa.String(length=64), nullable=False),
        sa.Column("review_status", sa.String(length=20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("review_status IN ('unreviewed', 'reviewed')", name=op.f("ck_book_page_review_status")),
        sa.CheckConstraint("pdf_page > 0", name=op.f("ck_book_page_pdf_page")),
        sa.ForeignKeyConstraint(["book_id"], ["s05_library.book_edition.id"], name=op.f("fk_book_page_book_id_book_edition")),
        sa.PrimaryKeyConstraint("book_id", "pdf_page", name=op.f("pk_book_page")),
        schema="s05_library",
    )
    op.add_column("student", sa.Column("watermark_code", sa.String(length=9), nullable=True), schema="s01_identity")
    _give_codes_to_existing_students()
    op.alter_column("student", "watermark_code", nullable=False, schema="s01_identity")
    op.create_unique_constraint(op.f("uq_student_watermark_code"), "student", ["watermark_code"], schema="s01_identity")


def _give_codes_to_existing_students() -> None:
    connection = op.get_bind()
    student = sa.table("student", sa.column("id", sa.Uuid()), sa.column("watermark_code", sa.String()), schema="s01_identity")
    taken: set[str] = set()
    for student_id in connection.execute(sa.select(student.c.id)).scalars().all():
        code = f"ط-{secrets.randbelow(10**7):07d}"
        while code in taken:
            code = f"ط-{secrets.randbelow(10**7):07d}"
        taken.add(code)
        connection.execute(sa.update(student).where(student.c.id == student_id).values(watermark_code=code))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("uq_student_watermark_code"), "student", schema="s01_identity", type_="unique")
    op.drop_column("student", "watermark_code", schema="s01_identity")
    op.drop_table("book_page", schema="s05_library")
    op.drop_table("processed_event", schema="s05_library")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s05_library",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s05_library")
    op.drop_table("operation", schema="s05_library")
    op.drop_table("book_edition", schema="s05_library")
