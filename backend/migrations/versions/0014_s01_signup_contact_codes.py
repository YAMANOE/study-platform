"""s01 sign-up in steps: the sign-up, its codes, and what is confirmed on the student

Existing students keep a family phone that nobody confirmed, and no email. Going back fails, and changes nothing, when an
email longer than 50 characters was stored meanwhile.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-30

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "development_message",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("destination", sa.String(length=254), nullable=False),
        sa.Column("code", sa.String(length=6), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_development_message")),
        schema="s01_identity",
    )
    op.create_index(
        op.f("ix_development_message_destination"), "development_message", ["destination"], unique=False, schema="s01_identity"
    )
    op.create_table(
        "signup",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("hashed_password", sa.String(length=100), nullable=False),
        sa.Column("family_phone", sa.String(length=13), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("family_phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signup")),
        schema="s01_identity",
    )
    op.create_index(op.f("ix_signup_expires_at"), "signup", ["expires_at"], unique=False, schema="s01_identity")
    op.create_index(
        "uq_signup_username_held",
        "signup",
        ["username"],
        unique=True,
        schema="s01_identity",
        postgresql_where=sa.text("family_phone_verified_at IS NOT NULL OR email_verified_at IS NOT NULL"),
    )
    op.create_table(
        "verification_code",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("destination_digest", sa.String(length=64), nullable=False),
        sa.Column("code_digest", sa.String(length=64), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("channel IN ('whatsapp', 'email')", name=op.f("ck_verification_code_channel")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verification_code")),
        schema="s01_identity",
    )
    op.create_index(
        "ix_verification_code_destination_digest_sent_at",
        "verification_code",
        ["destination_digest", "sent_at"],
        unique=False,
        schema="s01_identity",
    )
    op.create_index(
        "ix_verification_code_subject_id_sent_at",
        "verification_code",
        ["subject_id", "sent_at"],
        unique=False,
        schema="s01_identity",
    )
    op.add_column(
        "student", sa.Column("family_phone_verified_at", sa.DateTime(timezone=True), nullable=True), schema="s01_identity"
    )
    op.add_column("student", sa.Column("unverified_email", sa.String(length=254), nullable=True), schema="s01_identity")
    op.add_column("student", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True), schema="s01_identity")
    op.add_column("student", sa.Column("says_adult", sa.Boolean(), nullable=True), schema="s01_identity")
    op.create_index(op.f("ix_student_family_phone"), "student", ["family_phone"], unique=False, schema="s01_identity")
    op.alter_column(
        "user",
        "email",
        existing_type=sa.VARCHAR(length=50),
        type_=sa.String(length=254),
        existing_nullable=True,
        schema="s01_identity",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column(
        "user",
        "email",
        existing_type=sa.String(length=254),
        type_=sa.VARCHAR(length=50),
        existing_nullable=True,
        schema="s01_identity",
    )
    op.drop_index(op.f("ix_student_family_phone"), table_name="student", schema="s01_identity")
    op.drop_column("student", "says_adult", schema="s01_identity")
    op.drop_column("student", "email_verified_at", schema="s01_identity")
    op.drop_column("student", "unverified_email", schema="s01_identity")
    op.drop_column("student", "family_phone_verified_at", schema="s01_identity")
    op.drop_index("ix_verification_code_subject_id_sent_at", table_name="verification_code", schema="s01_identity")
    op.drop_index("ix_verification_code_destination_digest_sent_at", table_name="verification_code", schema="s01_identity")
    op.drop_table("verification_code", schema="s01_identity")
    op.drop_index(
        "uq_signup_username_held",
        table_name="signup",
        schema="s01_identity",
        postgresql_where=sa.text("family_phone_verified_at IS NOT NULL OR email_verified_at IS NOT NULL"),
    )
    op.drop_index(op.f("ix_signup_expires_at"), table_name="signup", schema="s01_identity")
    op.drop_table("signup", schema="s01_identity")
    op.drop_index(op.f("ix_development_message_destination"), table_name="development_message", schema="s01_identity")
    op.drop_table("development_message", schema="s01_identity")
