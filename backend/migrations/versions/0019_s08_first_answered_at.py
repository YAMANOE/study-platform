"""s08 when a question of the bank was first answered

The first answer decides (D241), and its day was in no record of the student's: ``touched_at`` moves with every later try,
hint and return. For attempts from before, it is read once from the events of their answers.

Revision ID: 0019
Revises: 0018
Create Date: 2027-01-01

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "bank_attempt", sa.Column("first_answered_at", sa.DateTime(timezone=True), nullable=True), schema="s08_practice"
    )
    op.execute(
        """
        UPDATE s08_practice.bank_attempt AS attempt
        SET first_answered_at = answers.first_at
        FROM (
            SELECT record_id, min(occurred_at) AS first_at
            FROM s08_practice.outbox_event
            WHERE event_type = 'PracticeScored'
            GROUP BY record_id
        ) AS answers
        WHERE answers.record_id = attempt.id::text AND attempt.first_option IS NOT NULL
        """
    )
    op.create_check_constraint(
        op.f("ck_bank_attempt_first_answered_at"),
        "bank_attempt",
        "first_answered_at IS NULL OR first_option IS NOT NULL",
        schema="s08_practice",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_bank_attempt_first_answered_at"), "bank_attempt", schema="s08_practice", type_="check")
    op.drop_column("bank_attempt", "first_answered_at", schema="s08_practice")
