"""Unanswered questions: what a visitor asked that the persona could not answer.

A visitor types these on the public page, so the row is visitor-controlled: text is redacted and
capped in the route before it lands here. ``text_norm`` is the dedupe key for repeated asks.

Revision ID: 20261226_0005
Revises: 20261225_0004
"""
from alembic import op
import sqlalchemy as sa

revision = "20261226_0005"
down_revision = "20261225_0004"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "5s"
STATEMENT_TIMEOUT = "60s"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(sa.text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
        bind.execute(sa.text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
    tables = set(sa.inspect(bind).get_table_names())
    if "unanswered_questions" in tables:
        return
    op.create_table(
        "unanswered_questions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("persona_id", sa.String(), sa.ForeignKey("personas.id"), nullable=False),
        sa.Column("conversation_id", sa.String(), nullable=False, server_default=""),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("text_norm", sa.String(), nullable=False, server_default=""),
        sa.Column("language", sa.String(), nullable=False, server_default=""),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("asked_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_asked_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_unanswered_questions_persona_id", "unanswered_questions", ["persona_id"])
    op.create_index("ix_unanswered_questions_text_norm", "unanswered_questions", ["text_norm"])


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "unanswered_questions" in tables:
        op.drop_table("unanswered_questions")
