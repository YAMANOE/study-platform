"""s09 exams: papers and keys, attempts with their clock, answers, receipts and platform faults

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "exam",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("grade", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("scope", sa.String(length=200), nullable=False),
        sa.Column("lesson_book_id", sa.String(length=40), nullable=True),
        sa.Column("lesson_first_page", sa.Integer(), nullable=True),
        sa.Column("curriculum_version", sa.String(length=200), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("counted_by_school", sa.Boolean(), nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("total_marks", sa.Integer(), nullable=False),
        sa.Column("review_status", sa.String(length=10), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('lesson', 'unit')", name=op.f("ck_exam_kind")),
        sa.CheckConstraint("review_status IN ('unreviewed', 'reviewed')", name=op.f("ck_exam_review_status")),
        sa.CheckConstraint("(lesson_book_id IS NULL) = (lesson_first_page IS NULL)", name=op.f("ck_exam_lesson")),
        sa.CheckConstraint("duration_seconds > 0", name=op.f("ck_exam_duration_seconds")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam")),
        schema="s09_exams",
    )
    op.create_index(
        "ix_exam_lesson_book_id_lesson_first_page",
        "exam",
        ["lesson_book_id", "lesson_first_page"],
        unique=False,
        schema="s09_exams",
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
        schema="s09_exams",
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
        schema="s09_exams",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s09_exams",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "platform_fault",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("recorded_by", sa.String(length=80), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ended_at > started_at", name=op.f("ck_platform_fault_ended_at")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_fault")),
        schema="s09_exams",
    )
    op.create_index(
        "uq_platform_fault_open",
        "platform_fault",
        [sa.literal_column("(ended_at IS NULL)")],
        unique=True,
        schema="s09_exams",
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s09_exams",
    )
    op.create_table(
        "exam_paper",
        sa.Column("exam_id", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("questions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["s09_exams.exam.id"], name=op.f("fk_exam_paper_exam_id_exam")),
        sa.PrimaryKeyConstraint("exam_id", "version", name=op.f("pk_exam_paper")),
        schema="s09_exams",
    )
    op.create_table(
        "attempt",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("exam_id", sa.String(length=40), nullable=False),
        sa.Column("paper_version", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("allowance_seconds", sa.Integer(), nullable=False),
        sa.Column("last_contact_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("away", sa.Boolean(), nullable=False),
        sa.Column("viewing", sa.String(length=40), nullable=True),
        sa.Column("last_presence_id", sa.Uuid(), nullable=True),
        sa.Column("check_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("state IN ('in_progress', 'submitted')", name=op.f("ck_attempt_state")),
        sa.ForeignKeyConstraint(
            ["exam_id", "paper_version"],
            ["s09_exams.exam_paper.exam_id", "s09_exams.exam_paper.version"],
            name=op.f("fk_attempt_exam_id_exam_paper"),
        ),
        sa.ForeignKeyConstraint(["exam_id"], ["s09_exams.exam.id"], name=op.f("fk_attempt_exam_id_exam")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attempt")),
        sa.UniqueConstraint("student_id", "exam_id", name=op.f("uq_attempt_student_id")),
        schema="s09_exams",
    )
    op.create_index(
        "ix_attempt_check_at",
        "attempt",
        ["check_at"],
        unique=False,
        schema="s09_exams",
        postgresql_where=sa.text("state = 'in_progress'"),
    )
    op.create_table(
        "exam_key",
        sa.Column("exam_id", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("questions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["exam_id", "version"],
            ["s09_exams.exam_paper.exam_id", "s09_exams.exam_paper.version"],
            name=op.f("fk_exam_key_exam_id_exam_paper"),
        ),
        sa.PrimaryKeyConstraint("exam_id", "version", name=op.f("pk_exam_key")),
        schema="s09_exams",
    )
    op.create_table(
        "answer",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("option_id", sa.String(length=8), nullable=True),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("marked", sa.Boolean(), nullable=False),
        sa.Column("spent_ms", sa.Integer(), nullable=False),
        sa.CheckConstraint("(option_id IS NULL) = (saved_at IS NULL)", name=op.f("ck_answer_saved_at")),
        sa.ForeignKeyConstraint(["attempt_id"], ["s09_exams.attempt.id"], name=op.f("fk_answer_attempt_id_attempt")),
        sa.PrimaryKeyConstraint("attempt_id", "question_id", name=op.f("pk_answer")),
        schema="s09_exams",
    )
    op.create_table(
        "answer_change",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("sequence", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("option_id", sa.String(length=8), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["s09_exams.attempt.id"], name=op.f("fk_answer_change_attempt_id_attempt")),
        sa.PrimaryKeyConstraint("attempt_id", "question_id", "sequence", name=op.f("pk_answer_change")),
        schema="s09_exams",
    )
    op.create_table(
        "outage",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ended_at > started_at", name=op.f("ck_outage_ended_at")),
        sa.ForeignKeyConstraint(["attempt_id"], ["s09_exams.attempt.id"], name=op.f("fk_outage_attempt_id_attempt")),
        sa.PrimaryKeyConstraint("attempt_id", "started_at", name=op.f("pk_outage")),
        schema="s09_exams",
    )
    op.create_table(
        "submission",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("receipt_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_by", sa.String(length=10), nullable=False),
        sa.Column("answered", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Integer(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.CheckConstraint("submitted_by IN ('student', 'time')", name=op.f("ck_submission_submitted_by")),
        sa.ForeignKeyConstraint(["attempt_id"], ["s09_exams.attempt.id"], name=op.f("fk_submission_attempt_id_attempt")),
        sa.PrimaryKeyConstraint("attempt_id", name=op.f("pk_submission")),
        sa.UniqueConstraint("receipt_id", name=op.f("uq_submission_receipt_id")),
        schema="s09_exams",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("submission", schema="s09_exams")
    op.drop_table("outage", schema="s09_exams")
    op.drop_table("answer_change", schema="s09_exams")
    op.drop_table("answer", schema="s09_exams")
    op.drop_table("exam_key", schema="s09_exams")
    op.drop_index(
        "ix_attempt_check_at", table_name="attempt", schema="s09_exams", postgresql_where=sa.text("state = 'in_progress'")
    )
    op.drop_table("attempt", schema="s09_exams")
    op.drop_table("exam_paper", schema="s09_exams")
    op.drop_table("processed_event", schema="s09_exams")
    op.drop_index(
        "uq_platform_fault_open", table_name="platform_fault", schema="s09_exams", postgresql_where=sa.text("ended_at IS NULL")
    )
    op.drop_table("platform_fault", schema="s09_exams")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s09_exams",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s09_exams")
    op.drop_table("operation", schema="s09_exams")
    op.drop_index("ix_exam_lesson_book_id_lesson_first_page", table_name="exam", schema="s09_exams")
    op.drop_table("exam", schema="s09_exams")
