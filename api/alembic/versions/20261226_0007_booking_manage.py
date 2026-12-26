"""Let a visitor cancel or move their own booking.

Three columns on bookings: the token that is the visitor's handle on their booking, a status so a
cancelled booking stops occupying its slot without losing the record, and the time it was moved
from. Existing rows get a token here, because a booking made before this change should still be
manageable from its confirmation.
"""
from alembic import op
import secrets
import sqlalchemy as sa

revision = "20261226_0007"
down_revision = "20261226_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("cancel_token", sa.String(), nullable=True))
    op.add_column("bookings", sa.Column("status", sa.String(), nullable=True))
    op.add_column("bookings", sa.Column("cancelled_at", sa.DateTime(), nullable=True))
    op.add_column("bookings", sa.Column("rescheduled_from", sa.String(), nullable=True))
    op.create_index("ix_bookings_cancel_token", "bookings", ["cancel_token"])

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id FROM bookings WHERE cancel_token IS NULL OR cancel_token = ''")).fetchall()
    for (bid,) in rows:
        conn.execute(sa.text("UPDATE bookings SET cancel_token = :t WHERE id = :i"),
                     {"t": secrets.token_urlsafe(18), "i": bid})
    conn.execute(sa.text("UPDATE bookings SET status = 'confirmed' WHERE status IS NULL OR status = ''"))
    conn.execute(sa.text("UPDATE bookings SET rescheduled_from = '' WHERE rescheduled_from IS NULL"))


def downgrade() -> None:
    op.drop_index("ix_bookings_cancel_token", table_name="bookings")
    for column in ("rescheduled_from", "cancelled_at", "status", "cancel_token"):
        op.drop_column("bookings", column)
