"""Remember when the owner last opened the studio.

The studio's new-arrivals count is derived from this timestamp rather than a notifications table:
bookings, leads and unanswered questions created after it are the ones worth showing, and opening
the studio clears them.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261226_0008"
down_revision = "20261226_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("owners", sa.Column("last_seen_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("owners", "last_seen_at")
