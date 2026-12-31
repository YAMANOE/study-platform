"""s09 the lessons an exam covers

Exams loaded before have none, and load again unchanged: the web then shows their scope in words.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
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
