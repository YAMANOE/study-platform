"""student grade and track, device browser and last activity

The new columns that may not be null have no value to give an existing row, so this stops, and
changes nothing, on a database that already holds students. None did when it was written.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-29 00:50:19.662481

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("student", sa.Column("grade", sa.SmallInteger(), nullable=False), schema="s01_identity")
    op.add_column("student", sa.Column("track", sa.String(length=60), nullable=True), schema="s01_identity")
    op.create_check_constraint(op.f("ck_student_grade"), "student", "grade IN (11, 12)", schema="s01_identity")
    op.add_column("student_device", sa.Column("browser_key", sa.String(length=64), nullable=False), schema="s01_identity")
    op.add_column(
        "student_device", sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False), schema="s01_identity"
    )
    op.drop_index(op.f("ix_student_device_student_id"), table_name="student_device", schema="s01_identity")
    op.create_unique_constraint(
        op.f("uq_student_device_student_id"), "student_device", ["student_id", "browser_key"], schema="s01_identity"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("uq_student_device_student_id"), "student_device", schema="s01_identity", type_="unique")
    op.create_index(op.f("ix_student_device_student_id"), "student_device", ["student_id"], unique=False, schema="s01_identity")
    op.drop_column("student_device", "last_activity_at", schema="s01_identity")
    op.drop_column("student_device", "browser_key", schema="s01_identity")
    op.drop_constraint(op.f("ck_student_grade"), "student", schema="s01_identity", type_="check")
    op.drop_column("student", "track", schema="s01_identity")
    op.drop_column("student", "grade", schema="s01_identity")
