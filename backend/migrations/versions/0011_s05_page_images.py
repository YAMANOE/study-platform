"""S05: smaller page image versions.

Placeholder created by the coordinator so that the chain stays linear while several agents work at the same time.
the agent building page image versions fills this file; nobody else edits it. If it needs no schema change it stays empty.
"""

from collections.abc import Sequence

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
