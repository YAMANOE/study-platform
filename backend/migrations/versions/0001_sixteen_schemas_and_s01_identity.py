"""sixteen schemas and s01 identity

Revision ID: 0001
Revises:
Create Date: 2026-12-28 23:56:41.775920

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Written out rather than imported: a migration must not change when the code does.
SCHEMAS = (
    "s01_identity",
    "s02_schools",
    "s03_finance",
    "s04_entitlements",
    "s05_library",
    "s06_content_prep",
    "s07_quality",
    "s08_practice",
    "s09_exams",
    "s10_assistant",
    "s11_progress",
    "s12_agent_ops",
    "s13_support",
    "s14_messaging",
    "s15_marketing",
    "s16_admin",
)


def upgrade() -> None:
    """Upgrade schema."""
    for schema in SCHEMAS:
        op.execute(sa.schema.CreateSchema(schema))

    op.create_table(
        "crudauth_counters",
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("count", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_crudauth_counters")),
        schema="s01_identity",
    )
    op.create_index(
        op.f("ix_crudauth_counters_expires_at"), "crudauth_counters", ["expires_at"], unique=False, schema="s01_identity"
    )
    op.create_table(
        "crudauth_store",
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_crudauth_store")),
        schema="s01_identity",
    )
    op.create_index(op.f("ix_crudauth_store_expires_at"), "crudauth_store", ["expires_at"], unique=False, schema="s01_identity")
    op.create_index(op.f("ix_crudauth_store_user_id"), "crudauth_store", ["user_id"], unique=False, schema="s01_identity")
    op.create_table(
        "operation",
        sa.Column("actor", sa.String(length=80), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("actor", "operation_id", name=op.f("pk_operation")),
        schema="s01_identity",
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
        schema="s01_identity",
    )
    op.create_index(
        "ix_outbox_event_pending",
        "outbox_event",
        ["position"],
        unique=False,
        schema="s01_identity",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.create_table(
        "processed_event",
        sa.Column("consumer", sa.String(length=100), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id", name=op.f("pk_processed_event")),
        schema="s01_identity",
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("name", name=op.f("uq_roles_name")),
        schema="s01_identity",
    )
    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=50), nullable=True),
        sa.Column("hashed_password", sa.String(length=100), nullable=False),
        sa.Column("profile_image_url", sa.String(length=2048), nullable=False),
        sa.Column("is_superuser", sa.Boolean(), nullable=False),
        sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("google_id", sa.String(length=50), nullable=True),
        sa.Column("github_id", sa.String(length=50), nullable=True),
        sa.Column("oauth_provider", sa.String(length=20), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False),
        sa.Column("oauth_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("oauth_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user")),
        schema="s01_identity",
    )
    op.create_index(op.f("ix_user_email"), "user", ["email"], unique=True, schema="s01_identity")
    op.create_index("ix_user_email_lower", "user", [sa.literal_column("lower(email)")], unique=True, schema="s01_identity")
    op.create_index(op.f("ix_user_github_id"), "user", ["github_id"], unique=True, schema="s01_identity")
    op.create_index(op.f("ix_user_google_id"), "user", ["google_id"], unique=True, schema="s01_identity")
    op.create_index(op.f("ix_user_username"), "user", ["username"], unique=True, schema="s01_identity")
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["role_id"], ["s01_identity.roles.id"], name=op.f("fk_role_permissions_role_id_roles"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_name", name=op.f("pk_role_permissions")),
        schema="s01_identity",
    )
    op.create_table(
        "student",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("family_phone", sa.String(length=16), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["s01_identity.user.id"], name=op.f("fk_student_account_id_user")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student")),
        sa.UniqueConstraint("account_id", name=op.f("uq_student_account_id")),
        schema="s01_identity",
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["role_id"], ["s01_identity.roles.id"], name=op.f("fk_user_roles_role_id_roles"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["s01_identity.user.id"], name=op.f("fk_user_roles_user_id_user"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id", name=op.f("pk_user_roles")),
        schema="s01_identity",
    )
    op.create_table(
        "student_device",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["s01_identity.student.id"], name=op.f("fk_student_device_student_id_student")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_device")),
        schema="s01_identity",
    )
    op.create_index(op.f("ix_student_device_student_id"), "student_device", ["student_id"], unique=False, schema="s01_identity")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_student_device_student_id"), table_name="student_device", schema="s01_identity")
    op.drop_table("student_device", schema="s01_identity")
    op.drop_table("user_roles", schema="s01_identity")
    op.drop_table("student", schema="s01_identity")
    op.drop_table("role_permissions", schema="s01_identity")
    op.drop_index(op.f("ix_user_username"), table_name="user", schema="s01_identity")
    op.drop_index(op.f("ix_user_google_id"), table_name="user", schema="s01_identity")
    op.drop_index(op.f("ix_user_github_id"), table_name="user", schema="s01_identity")
    op.drop_index("ix_user_email_lower", table_name="user", schema="s01_identity")
    op.drop_index(op.f("ix_user_email"), table_name="user", schema="s01_identity")
    op.drop_table("user", schema="s01_identity")
    op.drop_table("roles", schema="s01_identity")
    op.drop_table("processed_event", schema="s01_identity")
    op.drop_index(
        "ix_outbox_event_pending",
        table_name="outbox_event",
        schema="s01_identity",
        postgresql_where=sa.text("sent_at IS NULL AND quarantined_at IS NULL"),
    )
    op.drop_table("outbox_event", schema="s01_identity")
    op.drop_table("operation", schema="s01_identity")
    op.drop_index(op.f("ix_crudauth_store_user_id"), table_name="crudauth_store", schema="s01_identity")
    op.drop_index(op.f("ix_crudauth_store_expires_at"), table_name="crudauth_store", schema="s01_identity")
    op.drop_table("crudauth_store", schema="s01_identity")
    op.drop_index(op.f("ix_crudauth_counters_expires_at"), table_name="crudauth_counters", schema="s01_identity")
    op.drop_table("crudauth_counters", schema="s01_identity")

    # No CASCADE: a schema that still holds a table stops the downgrade.
    for schema in reversed(SCHEMAS):
        op.execute(sa.schema.DropSchema(schema))
