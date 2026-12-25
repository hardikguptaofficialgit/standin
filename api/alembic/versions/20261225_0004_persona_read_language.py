"""Add personas.read_language: the language the owner wants the Twyn read back in.

Empty means "the caller's language", which is what every existing persona does today, so the
column needs no backfill and no behaviour change until someone sets it.

Revision ID: 20261225_0004
Revises: 20261104_0003
"""
from alembic import op
import sqlalchemy as sa

revision = "20261225_0004"
down_revision = "20261104_0003"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "5s"
STATEMENT_TIMEOUT = "60s"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(sa.text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
        bind.execute(sa.text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
    columns = {c["name"] for c in sa.inspect(bind).get_columns("personas")}
    if "read_language" in columns:
        return
    op.add_column("personas", sa.Column("read_language", sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("personas")}
    if "read_language" in columns:
        op.drop_column("personas", "read_language")
