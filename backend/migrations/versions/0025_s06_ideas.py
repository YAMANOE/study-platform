"""s06 the ideas of a lesson, and the idea of each question

Revision ID: 0025
Revises: 0023
Create Date: 2027-01-02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0025"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "idea",
        sa.Column("id", sa.String(length=50), nullable=False),
        sa.Column("book_id", sa.String(length=40), nullable=False),
        sa.Column("lesson_first_page", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("covers", sa.Text(), nullable=False),
        sa.Column("pages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("merged_into", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("state IN ('proposed', 'confirmed')", name=op.f("ck_idea_state")),
        sa.CheckConstraint("merged_into <> id", name=op.f("ck_idea_merged_into")),
        sa.ForeignKeyConstraint(["merged_into"], ["s06_content_prep.idea.id"], name=op.f("fk_idea_merged_into_idea")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idea")),
        schema="s06_content_prep",
    )
    op.create_index("ix_idea_lesson", "idea", ["book_id", "lesson_first_page"], schema="s06_content_prep")
    op.create_table(
        "question_idea",
        sa.Column("question_id", sa.String(length=40), nullable=False),
        sa.Column("idea_id", sa.String(length=50), nullable=False),
        sa.Column("main", sa.Boolean(), nullable=False),
        sa.Column("files_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["s06_content_prep.generated_question.id"],
            name=op.f("fk_question_idea_question_id_generated_question"),
        ),
        sa.ForeignKeyConstraint(["idea_id"], ["s06_content_prep.idea.id"], name=op.f("fk_question_idea_idea_id_idea")),
        sa.PrimaryKeyConstraint("question_id", "idea_id", name=op.f("pk_question_idea")),
        schema="s06_content_prep",
    )
    op.create_index(
        "uq_question_idea_main",
        "question_idea",
        ["question_id"],
        unique=True,
        schema="s06_content_prep",
        postgresql_where=sa.text("main"),
    )
    op.create_index("ix_question_idea_idea_id", "question_idea", ["idea_id"], schema="s06_content_prep")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("question_idea", schema="s06_content_prep")
    op.drop_table("idea", schema="s06_content_prep")
