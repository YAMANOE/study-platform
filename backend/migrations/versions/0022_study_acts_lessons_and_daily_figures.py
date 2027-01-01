"""s01 the kind of an account, s08 study acts and lessons, s16 daily figures

What a student did before this is in no table: the saved places keep the last one alone. Every account that is there
counts as a real student until ``scripts/demo_students.py`` or ``scripts/mark_account.py`` says otherwise.

Revision ID: 0022
Revises: 0020
Create Date: 2027-01-02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "student", sa.Column("account_kind", sa.String(length=10), server_default="real", nullable=False), schema="s01_identity"
    )
    op.create_check_constraint(
        op.f("ck_student_account_kind"), "student", "account_kind IN ('real', 'demo', 'test')", schema="s01_identity"
    )
    op.create_table(
        "student_activity",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("pdf_page", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("act", sa.String(length=20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("first_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("pdf_page > 0", name=op.f("ck_student_activity_pdf_page")),
        sa.CheckConstraint(
            "act IN ('page_opened', 'explanation_watched', 'sheet_saved', 'question_answered')",
            name=op.f("ck_student_activity_act"),
        ),
        sa.PrimaryKeyConstraint("student_id", "book_id", "pdf_page", "act", "day", name=op.f("pk_student_activity")),
        schema="s08_practice",
    )
    op.create_index("ix_student_activity_day", "student_activity", ["day", "student_id", "act"], schema="s08_practice")
    op.create_table(
        "student_lesson",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("first_page", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("rule_version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("completed_on", sa.Date(), nullable=True),
        sa.CheckConstraint("completed_on >= started_on", name=op.f("ck_student_lesson_completed_on")),
        sa.PrimaryKeyConstraint("student_id", "book_id", "first_page", "rule_version", name=op.f("pk_student_lesson")),
        schema="s08_practice",
    )
    op.create_index("ix_student_lesson_started_on", "student_lesson", ["started_on"], schema="s08_practice")
    op.create_index(
        "ix_student_lesson_completed_on",
        "student_lesson",
        ["completed_on"],
        schema="s08_practice",
        postgresql_where=sa.text("completed_on IS NOT NULL"),
    )
    op.create_table(
        "daily_figure",
        sa.Column("figure", sa.String(length=40), nullable=False),
        sa.Column("scope", sa.String(length=40), nullable=False),
        sa.Column("definition_version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("top", sa.Integer(), nullable=False),
        sa.Column("base", sa.Integer(), nullable=True),
        sa.Column("students", sa.Integer(), nullable=False),
        sa.Column("complete", sa.Boolean(), nullable=False),
        sa.Column("counted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("top >= 0 AND students >= 0", name=op.f("ck_daily_figure_counts")),
        sa.CheckConstraint("base IS NULL OR base >= top", name=op.f("ck_daily_figure_base")),
        sa.PrimaryKeyConstraint("figure", "scope", "definition_version", "day", name=op.f("pk_daily_figure")),
        schema="s16_admin",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("daily_figure", schema="s16_admin")
    op.drop_table("student_lesson", schema="s08_practice")
    op.drop_table("student_activity", schema="s08_practice")
    op.drop_constraint(op.f("ck_student_account_kind"), "student", schema="s01_identity", type_="check")
    op.drop_column("student", "account_kind", schema="s01_identity")
