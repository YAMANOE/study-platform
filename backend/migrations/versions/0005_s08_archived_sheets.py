"""s08 archived sheets

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-29 12:21:29.562949

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "archived_sheet",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sheet_id", sa.Uuid(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("restored_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["sheet_id"], ["s08_practice.sheet.id"], name=op.f("fk_archived_sheet_sheet_id_sheet")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_archived_sheet")),
        sa.UniqueConstraint("sheet_id", "content_hash", name=op.f("uq_archived_sheet_sheet_id")),
        schema="s08_practice",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("archived_sheet", schema="s08_practice")
