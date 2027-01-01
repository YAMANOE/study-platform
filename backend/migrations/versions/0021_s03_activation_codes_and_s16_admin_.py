"""s03 activation codes and s16 admin actions

Three indexes come with them, for the pages staff read: students by the day they signed up, by how a username starts,
and by the plan they have now.

Revision ID: 0021
Revises: 0019
Create Date: 2027-01-01

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0021"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "activation_code",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code_digest", sa.String(length=64), nullable=False),
        sa.Column("tail", sa.String(length=4), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("plan", sa.String(length=10), nullable=False),
        sa.Column("months", sa.SmallInteger(), nullable=False),
        sa.Column("transfer_ref", sa.String(length=60), nullable=False),
        sa.Column("issued_by", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entitlement_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.Integer(), nullable=True),
        sa.Column("revoke_reason", sa.String(length=300), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("plan IN ('basic', 'plus', 'pro')", name=op.f("ck_activation_code_plan")),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by IS NULL) AND (revoked_at IS NULL) = (revoke_reason IS NULL)",
            name=op.f("ck_activation_code_revocation"),
        ),
        sa.CheckConstraint("(used_at IS NULL) = (entitlement_id IS NULL)", name=op.f("ck_activation_code_use")),
        sa.CheckConstraint("months BETWEEN 1 AND 12", name=op.f("ck_activation_code_months")),
        sa.CheckConstraint("used_at IS NULL OR revoked_at IS NULL", name=op.f("ck_activation_code_one_end")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activation_code")),
        sa.UniqueConstraint("code_digest", name=op.f("uq_activation_code_code_digest")),
        schema="s03_finance",
    )
    op.create_index(
        "ix_activation_code_issued_at_id", "activation_code", ["issued_at", "id"], unique=False, schema="s03_finance"
    )
    op.create_index("ix_activation_code_student_id", "activation_code", ["student_id"], unique=False, schema="s03_finance")
    op.create_index(
        "uq_activation_code_transfer",
        "activation_code",
        ["transfer_ref"],
        unique=True,
        schema="s03_finance",
        postgresql_where=sa.text("revoked_at IS NULL"),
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
        schema="s03_finance",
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
        schema="s03_finance",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s03_finance",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s03_finance",
    )
    op.create_table(
        "admin_action",
        sa.Column("position", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("actor_kind", sa.String(length=10), nullable=False),
        sa.Column("actor_id", sa.String(length=40), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("outcome", sa.String(length=10), nullable=False),
        sa.Column("target_kind", sa.String(length=20), nullable=True),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("detail", sa.String(length=60), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("device", sa.String(length=60), nullable=True),
        sa.Column("browser_key", sa.String(length=64), nullable=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.CheckConstraint("actor_kind IN ('staff', 'agent')", name=op.f("ck_admin_action_actor_kind")),
        sa.CheckConstraint("outcome IN ('done', 'refused')", name=op.f("ck_admin_action_outcome")),
        sa.CheckConstraint("(target_kind IS NULL) = (target_id IS NULL)", name=op.f("ck_admin_action_target")),
        sa.PrimaryKeyConstraint("position", name=op.f("pk_admin_action")),
        schema="s16_admin",
    )
    op.create_index("ix_admin_action_action", "admin_action", ["action", "position"], unique=False, schema="s16_admin")
    op.create_index(
        "ix_admin_action_refused",
        "admin_action",
        ["position"],
        unique=False,
        schema="s16_admin",
        postgresql_where=sa.text("outcome = 'refused'"),
    )
    op.create_index(
        "ix_admin_action_actor", "admin_action", ["actor_kind", "actor_id", "position"], unique=False, schema="s16_admin"
    )
    op.create_index(
        "ix_admin_action_target", "admin_action", ["target_kind", "target_id", "position"], unique=False, schema="s16_admin"
    )
    op.execute(
        """
        CREATE FUNCTION s16_admin.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'rows of % are kept as they were written', TG_TABLE_NAME; END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER admin_action_kept BEFORE UPDATE OR DELETE ON s16_admin.admin_action
        FOR EACH ROW EXECUTE FUNCTION s16_admin.refuse_change()
        """
    )
    op.create_index(
        "ix_entitlement_plan_ends_at",
        "entitlement",
        ["plan", "ends_at"],
        unique=False,
        schema="s04_entitlements",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index("ix_student_created_at_id", "student", ["created_at", "id"], unique=False, schema="s01_identity")
    op.create_index(
        "ix_user_username_start",
        "user",
        ["username"],
        unique=False,
        schema="s01_identity",
        postgresql_ops={"username": "text_pattern_ops"},
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_user_username_start", table_name="user", schema="s01_identity", postgresql_ops={"username": "text_pattern_ops"}
    )
    op.drop_index("ix_entitlement_plan_ends_at", table_name="entitlement", schema="s04_entitlements")
    op.drop_index("ix_student_created_at_id", table_name="student", schema="s01_identity")
    op.drop_index("ix_admin_action_refused", table_name="admin_action", schema="s16_admin")
    op.drop_index("ix_admin_action_action", table_name="admin_action", schema="s16_admin")
    op.drop_index("ix_admin_action_target", table_name="admin_action", schema="s16_admin")
    op.drop_index("ix_admin_action_actor", table_name="admin_action", schema="s16_admin")
    op.drop_table("admin_action", schema="s16_admin")
    op.execute("DROP FUNCTION s16_admin.refuse_change()")
    op.drop_table("processed_event", schema="s03_finance")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s03_finance",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s03_finance")
    op.drop_table("operation", schema="s03_finance")
    op.drop_index(
        "uq_activation_code_transfer",
        table_name="activation_code",
        schema="s03_finance",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index("ix_activation_code_student_id", table_name="activation_code", schema="s03_finance")
    op.drop_index("ix_activation_code_issued_at_id", table_name="activation_code", schema="s03_finance")
    op.drop_table("activation_code", schema="s03_finance")
