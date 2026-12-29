"""Lesson flow: prepared hints, help a student opened, furthest point of an explanation, place in each book.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "question_hints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question_hints")),
        sa.UniqueConstraint("activity_id", name=op.f("uq_question_hints_activity_id")),
        schema="s08_practice",
    )
    op.create_table(
        "help_opening",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=False),
        sa.Column("help", sa.String(length=10), nullable=False),
        sa.Column("content_version", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("help IN ('hint_1', 'hint_2', 'solution')", name=op.f("ck_help_opening_help")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_help_opening")),
        sa.UniqueConstraint("student_id", "activity_id", "help", name=op.f("uq_help_opening_student_id")),
        schema="s08_practice",
    )
    op.create_table(
        "book_place",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("pdf_page", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.String(length=100), nullable=True),
        sa.Column("view", sa.String(length=20), nullable=True),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("pdf_page > 0", name=op.f("ck_book_place_pdf_page")),
        sa.CheckConstraint("view IN ('question', 'explanation', 'sheet')", name=op.f("ck_book_place_view")),
        sa.CheckConstraint("(activity_id IS NULL) = (view IS NULL)", name=op.f("ck_book_place_activity_and_view")),
        sa.PrimaryKeyConstraint("student_id", "book_id", name=op.f("pk_book_place")),
        schema="s08_practice",
    )
    op.add_column("explanation_position", sa.Column("furthest_ms", sa.Integer(), nullable=True), schema="s08_practice")
    # The position is the only point known to have been reached before this column.
    op.execute("UPDATE s08_practice.explanation_position SET furthest_ms = position_ms")
    op.alter_column("explanation_position", "furthest_ms", nullable=False, schema="s08_practice")
    op.create_check_constraint(
        op.f("ck_explanation_position_furthest_ms"),
        "explanation_position",
        "furthest_ms >= position_ms",
        schema="s08_practice",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        op.f("ck_explanation_position_furthest_ms"), "explanation_position", schema="s08_practice", type_="check"
    )
    op.drop_column("explanation_position", "furthest_ms", schema="s08_practice")
    op.drop_table("book_place", schema="s08_practice")
    op.drop_table("help_opening", schema="s08_practice")
    op.drop_table("question_hints", schema="s08_practice")
