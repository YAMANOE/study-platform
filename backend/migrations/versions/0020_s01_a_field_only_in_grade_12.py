"""s01 a field only in grade 12

The field was free text that nothing checked. It is now the key of a field of the study plan, and only grade 12 has
fields (D248). Whatever a student of grade 11 had there meant nothing, and is cleared.

Revision ID: 0020
Revises: 0019
Create Date: 2027-01-01

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("UPDATE s01_identity.student SET track = NULL WHERE grade = 11 AND track IS NOT NULL")
    op.create_check_constraint(op.f("ck_student_track"), "student", "track IS NULL OR grade = 12", schema="s01_identity")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_student_track"), "student", schema="s01_identity", type_="check")
