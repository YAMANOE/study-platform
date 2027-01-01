"""s03 batches of activation codes

A code of a batch names no transfer, and no student until it is used.

Revision ID: 0025
Revises: 0021
Create Date: 2027-01-02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0025"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "s03_finance"
KIND = (
    "CASE WHEN batch_id IS NULL THEN student_id IS NOT NULL AND transfer_ref IS NOT NULL AND serial IS NULL"
    " ELSE transfer_ref IS NULL AND serial IS NOT NULL AND (student_id IS NULL) = (used_at IS NULL) END"
)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "code_batch",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("plan", sa.String(length=10), nullable=False),
        sa.Column("months", sa.SmallInteger(), nullable=False),
        sa.Column("size", sa.SmallInteger(), nullable=False),
        sa.Column("issued_by", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_by", sa.Integer(), nullable=True),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stopped_by", sa.Integer(), nullable=True),
        sa.Column("stop_reason", sa.String(length=300), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("plan IN ('basic', 'plus', 'pro')", name=op.f("ck_code_batch_plan")),
        sa.CheckConstraint("months BETWEEN 1 AND 12", name=op.f("ck_code_batch_months")),
        sa.CheckConstraint("size BETWEEN 1 AND 200", name=op.f("ck_code_batch_size")),
        sa.CheckConstraint("(activated_at IS NULL) = (activated_by IS NULL)", name=op.f("ck_code_batch_activation")),
        sa.CheckConstraint(
            "(stopped_at IS NULL) = (stopped_by IS NULL) AND (stopped_at IS NULL) = (stop_reason IS NULL)",
            name=op.f("ck_code_batch_stop"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_code_batch")),
        schema=SCHEMA,
    )
    op.create_index("ix_code_batch_issued_at_id", "code_batch", ["issued_at", "id"], unique=False, schema=SCHEMA)
    op.add_column("activation_code", sa.Column("batch_id", sa.Uuid(), nullable=True), schema=SCHEMA)
    op.add_column("activation_code", sa.Column("serial", sa.SmallInteger(), nullable=True), schema=SCHEMA)
    op.alter_column("activation_code", "student_id", existing_type=sa.Uuid(), nullable=True, schema=SCHEMA)
    op.alter_column("activation_code", "transfer_ref", existing_type=sa.String(length=60), nullable=True, schema=SCHEMA)
    op.create_foreign_key(
        op.f("fk_activation_code_batch_id_code_batch"),
        "activation_code",
        "code_batch",
        ["batch_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
    )
    op.create_check_constraint(op.f("ck_activation_code_kind"), "activation_code", KIND, schema=SCHEMA)
    op.create_index("uq_activation_code_batch_serial", "activation_code", ["batch_id", "serial"], unique=True, schema=SCHEMA)


def downgrade() -> None:
    """Downgrade schema. The codes of batches go with their table; the plans they opened stay."""
    op.execute(f"DELETE FROM {SCHEMA}.activation_code WHERE batch_id IS NOT NULL")
    op.drop_index("uq_activation_code_batch_serial", table_name="activation_code", schema=SCHEMA)
    op.drop_constraint(op.f("ck_activation_code_kind"), "activation_code", schema=SCHEMA, type_="check")
    op.drop_constraint(op.f("fk_activation_code_batch_id_code_batch"), "activation_code", schema=SCHEMA, type_="foreignkey")
    op.alter_column("activation_code", "transfer_ref", existing_type=sa.String(length=60), nullable=False, schema=SCHEMA)
    op.alter_column("activation_code", "student_id", existing_type=sa.Uuid(), nullable=False, schema=SCHEMA)
    op.drop_column("activation_code", "serial", schema=SCHEMA)
    op.drop_column("activation_code", "batch_id", schema=SCHEMA)
    op.drop_index("ix_code_batch_issued_at_id", table_name="code_batch", schema=SCHEMA)
    op.drop_table("code_batch", schema=SCHEMA)
