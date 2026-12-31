"""s10 assistant: conversations, preferences and held questions; s12: model calls and the owners' stop

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "conversation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=True),
        sa.Column("pdf_page", sa.Integer(), nullable=True),
        sa.Column("activity_id", sa.String(length=100), nullable=True),
        sa.Column("view", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("mode IN ('ask', 'explain_back')", name=op.f("ck_conversation_mode")),
        sa.CheckConstraint("(book_id IS NULL) = (pdf_page IS NULL)", name=op.f("ck_conversation_page_in_book")),
        sa.CheckConstraint("activity_id IS NULL OR pdf_page IS NOT NULL", name=op.f("ck_conversation_activity_on_page")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation")),
        schema="s10_assistant",
    )
    op.create_index(
        "ix_conversation_student_id", "conversation", ["student_id", "last_message_at"], unique=False, schema="s10_assistant"
    )
    op.create_table(
        "held_question",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("pdf_page", sa.Integer(), nullable=False),
        sa.Column("page_version", sa.Integer(), nullable=False),
        sa.Column("solution_version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=10), nullable=False),
        sa.Column("held_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("reason IN ('missing', 'conflict', 'unsettled')", name=op.f("ck_held_question_reason")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_held_question")),
        sa.UniqueConstraint("student_id", "activity_id", name=op.f("uq_held_question_student_id")),
        schema="s10_assistant",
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
        schema="s10_assistant",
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
        schema="s10_assistant",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s10_assistant",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "preference",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("key", sa.String(length=20), nullable=False),
        sa.Column("lasting", sa.Boolean(), nullable=False),
        sa.Column("value", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("lasting = (until IS NULL)", name=op.f("ck_preference_until")),
        sa.PrimaryKeyConstraint("student_id", "subject", "key", "lasting", name=op.f("pk_preference")),
        schema="s10_assistant",
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s10_assistant",
    )
    op.create_table(
        "model_call",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task", sa.String(length=40), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("adapter", sa.String(length=30), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("estimated_micros", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("first_text_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_micros", sa.BigInteger(), nullable=True),
        sa.Column("error", sa.String(length=40), nullable=True),
        sa.CheckConstraint("(state = 'started') = (ended_at IS NULL)", name=op.f("ck_model_call_ended")),
        sa.CheckConstraint("state IN ('started', 'succeeded', 'failed')", name=op.f("ck_model_call_state")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_call")),
        schema="s12_agent_ops",
    )
    op.create_index(
        "ix_model_call_student_started_at", "model_call", ["student_id", "started_at"], unique=False, schema="s12_agent_ops"
    )
    op.create_index("ix_model_call_task_started_at", "model_call", ["task", "started_at"], unique=False, schema="s12_agent_ops")
    op.create_table(
        "operation",
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("actor", "operation_id", name=op.f("pk_operation")),
        schema="s12_agent_ops",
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
        schema="s12_agent_ops",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s12_agent_ops",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s12_agent_ops",
    )
    op.create_table(
        "task_control",
        sa.Column("task", sa.String(length=40), nullable=False),
        sa.Column("stopped", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("changed_by", sa.Integer(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("task", name=op.f("pk_task_control")),
        schema="s12_agent_ops",
    )
    op.create_table(
        "message",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("author", sa.String(length=10), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=True),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=True),
        sa.Column("pdf_page", sa.Integer(), nullable=True),
        sa.Column("activity_id", sa.String(length=100), nullable=True),
        sa.Column("asked", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("more", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error", sa.String(length=40), nullable=True),
        sa.Column("call_id", sa.Uuid(), nullable=True),
        sa.Column("reservation_id", sa.Uuid(), nullable=True),
        sa.Column("stop_asked", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("begun_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("author IN ('student', 'assistant')", name=op.f("ck_message_author")),
        sa.CheckConstraint("state IN ('pending', 'done', 'stopped', 'failed')", name=op.f("ck_message_state")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["s10_assistant.conversation.id"],
            name=op.f("fk_message_conversation_id_conversation"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message")),
        sa.UniqueConstraint("conversation_id", "position", name=op.f("uq_message_conversation_id")),
        schema="s10_assistant",
    )
    op.create_index(
        "ix_message_student_activity", "message", ["student_id", "activity_id"], unique=False, schema="s10_assistant"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_message_student_activity", table_name="message", schema="s10_assistant")
    op.drop_table("message", schema="s10_assistant")
    op.drop_table("task_control", schema="s12_agent_ops")
    op.drop_table("processed_event", schema="s12_agent_ops")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s12_agent_ops",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s12_agent_ops")
    op.drop_table("operation", schema="s12_agent_ops")
    op.drop_index("ix_model_call_task_started_at", table_name="model_call", schema="s12_agent_ops")
    op.drop_index("ix_model_call_student_started_at", table_name="model_call", schema="s12_agent_ops")
    op.drop_table("model_call", schema="s12_agent_ops")
    op.drop_table("processed_event", schema="s10_assistant")
    op.drop_table("preference", schema="s10_assistant")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s10_assistant",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s10_assistant")
    op.drop_table("operation", schema="s10_assistant")
    op.drop_table("held_question", schema="s10_assistant")
    op.drop_index("ix_conversation_student_id", table_name="conversation", schema="s10_assistant")
    op.drop_table("conversation", schema="s10_assistant")
