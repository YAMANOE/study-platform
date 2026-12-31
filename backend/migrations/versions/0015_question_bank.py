"""the bank of generated questions: s06 what they say, s07 who may see them, s08 a student's attempts at them

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "generated_question",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("latest_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_generated_question")),
        schema="s06_content_prep",
    )
    op.create_table(
        "generation_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_generation_run")),
        schema="s06_content_prep",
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
        schema="s06_content_prep",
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
        schema="s06_content_prep",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s06_content_prep",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s06_content_prep",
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
        schema="s07_quality",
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
        schema="s07_quality",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s07_quality",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s07_quality",
    )
    op.create_table(
        "question_load",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("generated_hash", sa.String(length=64), nullable=False),
        sa.Column("checked_hash", sa.String(length=64), nullable=True),
        sa.Column("stock", sa.String(length=10), nullable=False),
        sa.Column("options_only", sa.String(length=20), nullable=False),
        sa.Column("options_guessed", sa.Integer(), nullable=True),
        sa.Column("options_tried", sa.Integer(), nullable=True),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("options_only IN ('passed', 'failed', 'not_measured')", name=op.f("ck_question_load_options_only")),
        sa.CheckConstraint("stock IN ('practice', 'exam')", name=op.f("ck_question_load_stock")),
        sa.CheckConstraint("options_guessed <= options_tried", name=op.f("ck_question_load_guessed")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question_load")),
        schema="s07_quality",
    )
    op.create_table(
        "question_release",
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("needs_specialist", sa.Boolean(), nullable=False),
        sa.Column("stock", sa.String(length=10), nullable=False),
        sa.Column("options_only", sa.String(length=20), nullable=False),
        sa.Column("allow_practice", sa.Boolean(), nullable=False),
        sa.Column("allow_similar", sa.Boolean(), nullable=False),
        sa.Column("allow_exam", sa.Boolean(), nullable=False),
        sa.Column("allow_mastery", sa.Boolean(), nullable=False),
        sa.Column("allow_unlock", sa.Boolean(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_reason", sa.Text(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(state = 'withdrawn') = (withdrawn_reason IS NOT NULL)", name=op.f("ck_question_release_withdrawn")
        ),
        sa.CheckConstraint(
            "CASE stock WHEN 'exam' THEN NOT (allow_practice OR allow_similar) ELSE NOT allow_exam END",
            name=op.f("ck_question_release_own_stock"),
        ),
        sa.CheckConstraint("NOT (needs_specialist AND state = 'confirmed')", name=op.f("ck_question_release_specialist")),
        sa.CheckConstraint(
            "options_only = 'passed' OR NOT (allow_exam OR allow_mastery OR allow_unlock)",
            name=op.f("ck_question_release_guessable"),
        ),
        sa.CheckConstraint(
            "options_only IN ('passed', 'failed', 'not_measured')", name=op.f("ck_question_release_options_only")
        ),
        sa.CheckConstraint(
            "state = 'confirmed' OR NOT (allow_practice OR allow_similar OR allow_exam OR allow_mastery OR allow_unlock)",
            name=op.f("ck_question_release_only_confirmed"),
        ),
        sa.CheckConstraint(
            "state IN ('generated', 'confirmed', 'held', 'rejected', 'withdrawn')", name=op.f("ck_question_release_state")
        ),
        sa.CheckConstraint("stock IN ('practice', 'exam')", name=op.f("ck_question_release_stock")),
        sa.PrimaryKeyConstraint("question_id", "version", name=op.f("pk_question_release")),
        schema="s07_quality",
    )
    op.create_index(
        "uq_question_release_current",
        "question_release",
        ["question_id"],
        unique=True,
        schema="s07_quality",
        postgresql_where=sa.text("is_current"),
    )
    op.create_table(
        "bank_attempt",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("question_version", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("lesson_first_page", sa.Integer(), nullable=False),
        sa.Column("asked_as", sa.String(length=10), nullable=False),
        sa.Column("given_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("touched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("first_option", sa.String(length=1), nullable=True),
        sa.Column("first_correct", sa.Boolean(), nullable=True),
        sa.Column("first_with_hints", sa.Integer(), nullable=False),
        sa.Column("last_option", sa.String(length=1), nullable=True),
        sa.Column("solved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("solved_with_hints", sa.Integer(), nullable=True),
        sa.Column("solution_opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("asked_as IN ('practice', 'similar')", name=op.f("ck_bank_attempt_asked_as")),
        sa.CheckConstraint("(first_option IS NULL) = (first_correct IS NULL)", name=op.f("ck_bank_attempt_first")),
        sa.CheckConstraint("(first_option IS NULL) = (last_option IS NULL)", name=op.f("ck_bank_attempt_last")),
        sa.CheckConstraint(
            "finished_at IS NOT NULL OR (solved_at IS NULL AND solution_opened_at IS NULL)",
            name=op.f("ck_bank_attempt_finished"),
        ),
        sa.CheckConstraint("solved_at IS NULL OR tries > 0", name=op.f("ck_bank_attempt_solved")),
        sa.CheckConstraint("tries >= 0 AND (tries = 0) = (first_option IS NULL)", name=op.f("ck_bank_attempt_tries")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_attempt")),
        schema="s08_practice",
    )
    op.create_index(
        "ix_bank_attempt_question", "bank_attempt", ["student_id", "question_id"], unique=False, schema="s08_practice"
    )
    op.create_index(
        "uq_bank_attempt_open",
        "bank_attempt",
        ["student_id", "question_id"],
        unique=True,
        schema="s08_practice",
        postgresql_where=sa.text("finished_at IS NULL"),
    )
    op.create_table(
        "generated_question_version",
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("lesson_first_page", sa.Integer(), nullable=False),
        sa.Column("pages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("elements", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("path", sa.SmallInteger(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("pattern_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("skill", sa.String(length=200), nullable=False),
        sa.Column("difficulty", sa.String(length=200), nullable=False),
        sa.Column("needs_diacritics", sa.Boolean(), nullable=False),
        sa.Column("content", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("protected_place", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("repair", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "content IS NOT NULL OR protected_place IS NOT NULL", name=op.f("ck_generated_question_version_content_or_place")
        ),
        sa.CheckConstraint("path IN (0, 1, 2)", name=op.f("ck_generated_question_version_path")),
        sa.CheckConstraint("version > 0", name=op.f("ck_generated_question_version_version")),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["s06_content_prep.generated_question.id"],
            name=op.f("fk_generated_question_version_question_id_generated_question"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["s06_content_prep.generation_run.id"], name=op.f("fk_generated_question_version_run_id_generation_run")
        ),
        sa.PrimaryKeyConstraint("question_id", "version", name=op.f("pk_generated_question_version")),
        schema="s06_content_prep",
    )
    op.create_index(
        "ix_generated_question_version_lesson",
        "generated_question_version",
        ["book_id", "lesson_first_page"],
        unique=False,
        schema="s06_content_prep",
    )
    op.create_table(
        "question_check",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("load_id", sa.Uuid(), nullable=False),
        sa.Column("from_checker", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["load_id"], ["s07_quality.question_load.id"], name=op.f("fk_question_check_load_id_question_load")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question_check")),
        sa.UniqueConstraint("question_id", "version", "load_id", name=op.f("uq_question_check_question_id")),
        schema="s07_quality",
    )
    op.create_table(
        "question_reveal",
        sa.Column("revealing_id", sa.String(length=40), nullable=False),
        sa.Column("revealed_id", sa.String(length=40), nullable=False),
        sa.Column("load_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("revealing_id <> revealed_id", name=op.f("ck_question_reveal_two_questions")),
        sa.ForeignKeyConstraint(
            ["load_id"], ["s07_quality.question_load.id"], name=op.f("fk_question_reveal_load_id_question_load")
        ),
        sa.PrimaryKeyConstraint("revealing_id", "revealed_id", name=op.f("pk_question_reveal")),
        schema="s07_quality",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("question_reveal", schema="s07_quality")
    op.drop_table("question_check", schema="s07_quality")
    op.drop_index("ix_generated_question_version_lesson", table_name="generated_question_version", schema="s06_content_prep")
    op.drop_table("generated_question_version", schema="s06_content_prep")
    op.drop_index(
        "uq_bank_attempt_open",
        table_name="bank_attempt",
        schema="s08_practice",
        postgresql_where=sa.text("finished_at IS NULL"),
    )
    op.drop_index("ix_bank_attempt_question", table_name="bank_attempt", schema="s08_practice")
    op.drop_table("bank_attempt", schema="s08_practice")
    op.drop_index(
        "uq_question_release_current",
        table_name="question_release",
        schema="s07_quality",
        postgresql_where=sa.text("is_current"),
    )
    op.drop_table("question_release", schema="s07_quality")
    op.drop_table("question_load", schema="s07_quality")
    op.drop_table("processed_event", schema="s07_quality")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s07_quality",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s07_quality")
    op.drop_table("operation", schema="s07_quality")
    op.drop_table("processed_event", schema="s06_content_prep")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s06_content_prep",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s06_content_prep")
    op.drop_table("operation", schema="s06_content_prep")
    op.drop_table("generation_run", schema="s06_content_prep")
    op.drop_table("generated_question", schema="s06_content_prep")
