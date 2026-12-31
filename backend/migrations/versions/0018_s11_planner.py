"""s11 plan tasks, plan rounds and plan settings

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "plan_round",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_round")),
        schema="s11_progress",
    )
    op.create_index("ix_plan_round_student_id", "plan_round", ["student_id", "applied_at"], unique=False, schema="s11_progress")
    op.create_table(
        "plan_setting",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("student_id", name=op.f("pk_plan_setting")),
        schema="s11_progress",
    )
    op.create_table(
        "plan_task",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("origin", sa.String(length=10), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("last_page", sa.Integer(), nullable=False),
        sa.Column("minutes", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lesson_first_page", sa.Integer(), nullable=True),
        sa.Column("activity_id", sa.String(length=100), nullable=True),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("start_minute", sa.SmallInteger(), nullable=True),
        sa.Column("pinned", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_by", sa.String(length=10), nullable=True),
        sa.Column("moved_from_day", sa.Date(), nullable=True),
        sa.Column("moved_from_start", sa.SmallInteger(), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("before", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("round_id", sa.Uuid(), nullable=True),
        sa.Column("replaced_by", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("origin IN ('student', 'planner')", name=op.f("ck_plan_task_origin")),
        sa.CheckConstraint("(done_at IS NULL) = (done_by IS NULL)", name=op.f("ck_plan_task_done")),
        sa.CheckConstraint("NOT pinned OR start_minute IS NOT NULL", name=op.f("ck_plan_task_pinned")),
        sa.CheckConstraint("last_page >= page", name=op.f("ck_plan_task_pages")),
        sa.CheckConstraint("minutes BETWEEN 5 AND 240", name=op.f("ck_plan_task_minutes")),
        sa.CheckConstraint(
            "start_minute IS NULL OR (start_minute >= 0 AND start_minute + minutes <= 1440)", name=op.f("ck_plan_task_hours")
        ),
        sa.CheckConstraint("start_minute IS NULL OR day IS NOT NULL", name=op.f("ck_plan_task_start")),
        sa.ForeignKeyConstraint(
            ["replaced_by"], ["s11_progress.plan_round.id"], name=op.f("fk_plan_task_replaced_by_plan_round")
        ),
        sa.ForeignKeyConstraint(["round_id"], ["s11_progress.plan_round.id"], name=op.f("fk_plan_task_round_id_plan_round")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_task")),
        schema="s11_progress",
    )
    op.create_index("ix_plan_task_student_day", "plan_task", ["student_id", "day"], unique=False, schema="s11_progress")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_plan_task_student_day", table_name="plan_task", schema="s11_progress")
    op.drop_table("plan_task", schema="s11_progress")
    op.drop_table("plan_setting", schema="s11_progress")
    op.drop_index("ix_plan_round_student_id", table_name="plan_round", schema="s11_progress")
    op.drop_table("plan_round", schema="s11_progress")
