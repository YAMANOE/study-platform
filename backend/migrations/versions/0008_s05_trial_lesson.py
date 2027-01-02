"""s05 trial lesson of a subject

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("book_edition", sa.Column("trial_first_page", sa.Integer(), nullable=True), schema="s05_library")
    op.add_column("book_edition", sa.Column("trial_last_page", sa.Integer(), nullable=True), schema="s05_library")
    op.create_check_constraint(
        op.f("ck_book_edition_trial_lesson"),
        "book_edition",
        "(trial_first_page IS NULL) = (trial_last_page IS NULL) AND trial_first_page <= trial_last_page",
        schema="s05_library",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_book_edition_trial_lesson"), "book_edition", schema="s05_library", type_="check")
    op.drop_column("book_edition", "trial_last_page", schema="s05_library")
    op.drop_column("book_edition", "trial_first_page", schema="s05_library")
