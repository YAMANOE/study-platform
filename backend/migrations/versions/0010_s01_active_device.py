"""s01 active study device and its moves, recovery codes, and requests to recover an account

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "recovery_code",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("code_digest", sa.String(length=64), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["s01_identity.student.id"], name=op.f("fk_recovery_code_student_id_student")),
        sa.PrimaryKeyConstraint("student_id", name=op.f("pk_recovery_code")),
        schema="s01_identity",
    )
    op.create_table(
        "recovery_request",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=32), nullable=True),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("approved_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("(state = 'completed') = (completed_at IS NOT NULL)", name=op.f("ck_recovery_request_completion")),
        sa.CheckConstraint(
            "(state IN ('approved', 'completed')) = (student_id IS NOT NULL AND approved_until IS NOT NULL)",
            name=op.f("ck_recovery_request_approval"),
        ),
        sa.CheckConstraint(
            "state IN ('open', 'referred', 'approved', 'refused', 'completed')", name=op.f("ck_recovery_request_state")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["s01_identity.student.id"], name=op.f("fk_recovery_request_student_id_student")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_request")),
        schema="s01_identity",
    )
    op.create_index(
        "ix_recovery_request_state_asked_at", "recovery_request", ["state", "asked_at"], unique=False, schema="s01_identity"
    )
    op.create_table(
        "study_move",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("from_device_id", sa.Uuid(), nullable=False),
        sa.Column("to_device_id", sa.Uuid(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("moved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["s01_identity.student.id"], name=op.f("fk_study_move_student_id_student")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_study_move")),
        schema="s01_identity",
    )
    op.create_index(
        "ix_study_move_student_id_moved_at", "study_move", ["student_id", "moved_at"], unique=False, schema="s01_identity"
    )
    op.create_table(
        "active_study",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("since", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["device_id"], ["s01_identity.student_device.id"], name=op.f("fk_active_study_device_id_student_device")
        ),
        sa.ForeignKeyConstraint(["student_id"], ["s01_identity.student.id"], name=op.f("fk_active_study_student_id_student")),
        sa.PrimaryKeyConstraint("student_id", name=op.f("pk_active_study")),
        schema="s01_identity",
    )
    op.create_table(
        "recovery_decision",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=10), nullable=False),
        sa.Column("basis", sa.String(length=30), nullable=True),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("decided_by", sa.Integer(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('approve', 'refuse', 'refer')", name=op.f("ck_recovery_decision_decision")),
        sa.ForeignKeyConstraint(["decided_by"], ["s01_identity.user.id"], name=op.f("fk_recovery_decision_decided_by_user")),
        sa.ForeignKeyConstraint(
            ["request_id"], ["s01_identity.recovery_request.id"], name=op.f("fk_recovery_decision_request_id_recovery_request")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_decision")),
        schema="s01_identity",
    )
    op.create_index(
        op.f("ix_recovery_decision_request_id"), "recovery_decision", ["request_id"], unique=False, schema="s01_identity"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_recovery_decision_request_id"), table_name="recovery_decision", schema="s01_identity")
    op.drop_table("recovery_decision", schema="s01_identity")
    op.drop_table("active_study", schema="s01_identity")
    op.drop_index("ix_study_move_student_id_moved_at", table_name="study_move", schema="s01_identity")
    op.drop_table("study_move", schema="s01_identity")
    op.drop_index("ix_recovery_request_state_asked_at", table_name="recovery_request", schema="s01_identity")
    op.drop_table("recovery_request", schema="s01_identity")
    op.drop_table("recovery_code", schema="s01_identity")
