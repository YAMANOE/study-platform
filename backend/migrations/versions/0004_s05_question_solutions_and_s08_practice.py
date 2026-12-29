"""s05 question solutions, s08 explanation positions and sheets

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-29 11:20:14.834882

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "explanation_position",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("explanation_version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("position_ms", sa.Integer(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("client_sequence", sa.BigInteger(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("position_ms >= 0", name=op.f("ck_explanation_position_position_ms")),
        sa.CheckConstraint("step_index >= 0", name=op.f("ck_explanation_position_step_index")),
        sa.PrimaryKeyConstraint("student_id", "activity_id", "explanation_version", name=op.f("pk_explanation_position")),
        schema="s08_practice",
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
        schema="s08_practice",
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
        schema="s08_practice",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s08_practice",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s08_practice",
    )
    op.create_table(
        "sheet",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision > 0", name=op.f("ck_sheet_revision")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sheet")),
        sa.UniqueConstraint("student_id", "activity_id", name=op.f("uq_sheet_student_id")),
        schema="s08_practice",
    )
    op.create_table(
        "rejected_sheet_copy",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sheet_id", sa.Uuid(), nullable=False),
        sa.Column("base_revision", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["sheet_id"], ["s08_practice.sheet.id"], name=op.f("fk_rejected_sheet_copy_sheet_id_sheet")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rejected_sheet_copy")),
        sa.UniqueConstraint("sheet_id", "content_hash", name=op.f("uq_rejected_sheet_copy_sheet_id")),
        schema="s08_practice",
    )
    op.create_table(
        "question_solution",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("pdf_page", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["book_id", "pdf_page"],
            ["s05_library.book_page.book_id", "s05_library.book_page.pdf_page"],
            name=op.f("fk_question_solution_book_id_book_page"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question_solution")),
        sa.UniqueConstraint("activity_id", name=op.f("uq_question_solution_activity_id")),
        schema="s05_library",
    )
    op.create_index(
        "ix_question_solution_page", "question_solution", ["book_id", "pdf_page"], unique=False, schema="s05_library"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_question_solution_page", table_name="question_solution", schema="s05_library")
    op.drop_table("question_solution", schema="s05_library")
    op.drop_table("rejected_sheet_copy", schema="s08_practice")
    op.drop_table("sheet", schema="s08_practice")
    op.drop_table("processed_event", schema="s08_practice")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s08_practice",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s08_practice")
    op.drop_table("operation", schema="s08_practice")
    op.drop_table("explanation_position", schema="s08_practice")
