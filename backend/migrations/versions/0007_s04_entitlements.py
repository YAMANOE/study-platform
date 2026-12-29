"""s04 entitlements and counted usage, s01 consent

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "entitlement",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("plan", sa.String(length=10), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("granted_by", sa.Integer(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.Integer(), nullable=True),
        sa.Column("revoke_reason", sa.String(length=300), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("plan IN ('basic', 'plus', 'pro')", name=op.f("ck_entitlement_plan")),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by IS NULL) AND (revoked_at IS NULL) = (revoke_reason IS NULL)",
            name=op.f("ck_entitlement_revocation"),
        ),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_entitlement_period")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_entitlement")),
        schema="s04_entitlements",
    )
    op.create_index(
        "ix_entitlement_student_id_starts_at",
        "entitlement",
        ["student_id", "starts_at"],
        unique=False,
        schema="s04_entitlements",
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
        schema="s04_entitlements",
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
        schema="s04_entitlements",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s04_entitlements",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s04_entitlements",
    )
    op.create_table(
        "usage_reservation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("entitlement_id", sa.Uuid(), nullable=False),
        sa.Column("feature_key", sa.String(length=50), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("state IN ('reserved', 'confirmed', 'released')", name=op.f("ck_usage_reservation_state")),
        sa.CheckConstraint("amount > 0", name=op.f("ck_usage_reservation_amount")),
        sa.ForeignKeyConstraint(
            ["entitlement_id"],
            ["s04_entitlements.entitlement.id"],
            name=op.f("fk_usage_reservation_entitlement_id_entitlement"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usage_reservation")),
        sa.UniqueConstraint("student_id", "feature_key", "operation_id", name=op.f("uq_usage_reservation_student_id")),
        schema="s04_entitlements",
    )
    op.create_index(
        "ix_usage_reservation_entitlement_id_feature_key",
        "usage_reservation",
        ["entitlement_id", "feature_key"],
        unique=False,
        schema="s04_entitlements",
    )
    op.create_table(
        "consent_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["s01_identity.student.id"], name=op.f("fk_consent_link_student_id_student")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent_link")),
        schema="s01_identity",
    )
    op.create_index(op.f("ix_consent_link_student_id"), "consent_link", ["student_id"], unique=False, schema="s01_identity")
    op.create_table(
        "consent",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("text_version", sa.String(length=40), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("given_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("link_id", sa.Uuid(), nullable=True),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_by", sa.String(length=10), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(kind = 'guardian' AND link_id IS NOT NULL AND birth_date IS NULL) "
            "OR (kind = 'self' AND link_id IS NULL AND birth_date IS NOT NULL)",
            name=op.f("ck_consent_kind"),
        ),
        sa.CheckConstraint("(withdrawn_at IS NULL) = (withdrawn_by IS NULL)", name=op.f("ck_consent_withdrawal")),
        sa.ForeignKeyConstraint(["link_id"], ["s01_identity.consent_link.id"], name=op.f("fk_consent_link_id_consent_link")),
        sa.ForeignKeyConstraint(["student_id"], ["s01_identity.student.id"], name=op.f("fk_consent_student_id_student")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent")),
        sa.UniqueConstraint("link_id", name=op.f("uq_consent_link_id")),
        schema="s01_identity",
    )
    op.create_index(
        "uq_consent_in_force",
        "consent",
        ["student_id"],
        unique=True,
        schema="s01_identity",
        postgresql_where=sa.text("withdrawn_at IS NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_consent_in_force", table_name="consent", schema="s01_identity", postgresql_where=sa.text("withdrawn_at IS NULL")
    )
    op.drop_table("consent", schema="s01_identity")
    op.drop_index(op.f("ix_consent_link_student_id"), table_name="consent_link", schema="s01_identity")
    op.drop_table("consent_link", schema="s01_identity")
    op.drop_index("ix_usage_reservation_entitlement_id_feature_key", table_name="usage_reservation", schema="s04_entitlements")
    op.drop_table("usage_reservation", schema="s04_entitlements")
    op.drop_table("processed_event", schema="s04_entitlements")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s04_entitlements",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s04_entitlements")
    op.drop_table("operation", schema="s04_entitlements")
    op.drop_index("ix_entitlement_student_id_starts_at", table_name="entitlement", schema="s04_entitlements")
    op.drop_table("entitlement", schema="s04_entitlements")
