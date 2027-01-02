"""s05 a place for teacher's guides

They ground the assistant beside the student's books. In tables of their own, so that nothing that lists or shows a
student's books can show one. Nothing is loaded into them yet.

Revision ID: 0023
Revises: 0026
Create Date: 2027-01-01

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0023"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "s05_library"


def _times() -> list[sa.Column[sa.DateTime]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "teacher_guide",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("grade", sa.SmallInteger(), nullable=False),
        sa.Column("source_file_hash", sa.String(length=64), nullable=False),
        *_times(),
        sa.CheckConstraint("grade IN (11, 12)", name=op.f("ck_teacher_guide_grade")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teacher_guide")),
        schema=SCHEMA,
    )
    op.create_index("ix_teacher_guide_subject", "teacher_guide", ["title", "grade"], schema=SCHEMA)
    op.create_table(
        "teacher_guide_page",
        sa.Column("guide_id", sa.String(length=40), nullable=False),
        sa.Column("pdf_page", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("printed_page_number", sa.String(length=20), nullable=True),
        sa.Column("record", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        *_times(),
        sa.CheckConstraint("pdf_page > 0", name=op.f("ck_teacher_guide_page_pdf_page")),
        sa.ForeignKeyConstraint(
            ["guide_id"], [f"{SCHEMA}.teacher_guide.id"], name=op.f("fk_teacher_guide_page_guide_id_teacher_guide")
        ),
        sa.PrimaryKeyConstraint("guide_id", "pdf_page", name=op.f("pk_teacher_guide_page")),
        schema=SCHEMA,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("teacher_guide_page", schema=SCHEMA)
    op.drop_index("ix_teacher_guide_subject", table_name="teacher_guide", schema=SCHEMA)
    op.drop_table("teacher_guide", schema=SCHEMA)
