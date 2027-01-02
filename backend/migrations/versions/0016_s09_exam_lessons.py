"""s09 the lessons an exam covers

Exams loaded before have none, and load again unchanged: the web then shows their scope in words.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "exam",
        sa.Column("lessons", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        schema="s09_exams",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("exam", "lessons", schema="s09_exams")
