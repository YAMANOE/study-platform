"""s11 progress: exams on the record, what each question shows, opened help and the student's work on mistake cards

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "card_work",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("noted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("restored_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("student_id", "card_id", name=op.f("pk_card_work")),
        schema="s11_progress",
    )
    op.create_table(
        "exam_record",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("exam_id", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("grade", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("scope", sa.String(length=200), nullable=False),
        sa.Column("lesson_book_id", sa.String(length=40), nullable=True),
        sa.Column("lesson_first_page", sa.Integer(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("total_marks", sa.Integer(), nullable=False),
        sa.CheckConstraint("(lesson_book_id IS NULL) = (lesson_first_page IS NULL)", name=op.f("ck_exam_record_lesson")),
        sa.PrimaryKeyConstraint("attempt_id", name=op.f("pk_exam_record")),
        schema="s11_progress",
    )
    op.create_index("ix_exam_record_student_id", "exam_record", ["student_id"], unique=False, schema="s11_progress")
    op.create_table(
        "help_record",
        sa.Column("opening_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("help", sa.String(length=10), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("opening_id", name=op.f("pk_help_record")),
        schema="s11_progress",
    )
    op.create_index("ix_help_record_student_id", "help_record", ["student_id"], unique=False, schema="s11_progress")
    op.create_table(
        "operation",
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("actor", "operation_id", name=op.f("pk_operation")),
        schema="s11_progress",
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
        schema="s11_progress",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s11_progress",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s11_progress",
    )
    op.create_table(
        "evidence",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(length=10), nullable=False),
        sa.Column("idea", sa.String(length=200), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("spent_ms", sa.Integer(), nullable=False),
        sa.Column("cause", sa.String(length=100), nullable=True),
        sa.CheckConstraint("cause IS NULL OR outcome = 'wrong'", name=op.f("ck_evidence_cause")),
        sa.CheckConstraint("outcome IN ('correct', 'wrong', 'blank')", name=op.f("ck_evidence_outcome")),
        sa.ForeignKeyConstraint(
            ["attempt_id"], ["s11_progress.exam_record.attempt_id"], name=op.f("fk_evidence_attempt_id_exam_record")
        ),
        sa.PrimaryKeyConstraint("attempt_id", "question_id", name=op.f("pk_evidence")),
        schema="s11_progress",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("evidence", schema="s11_progress")
    op.drop_table("processed_event", schema="s11_progress")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s11_progress",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s11_progress")
    op.drop_table("operation", schema="s11_progress")
    op.drop_index("ix_help_record_student_id", table_name="help_record", schema="s11_progress")
    op.drop_table("help_record", schema="s11_progress")
    op.drop_index("ix_exam_record_student_id", table_name="exam_record", schema="s11_progress")
    op.drop_table("exam_record", schema="s11_progress")
    op.drop_table("card_work", schema="s11_progress")
