"""Give the demo persona its two real links.

The persona's links are rows the owner edits in Studio. Until Google sign-in is open there is no
way to reach Studio on the deployment, so this sets them once, by migration, on the demo handles
only. Both URLs are the ones printed on his resume; nothing is guessed and nothing else on the
persona is touched. Running it twice changes nothing.

Revision ID: 20261226_0006
Revises: 20261226_0005
"""
from alembic import op
import json
import sqlalchemy as sa

revision = "20261226_0006"
down_revision = "20261226_0005"
branch_labels = None
depends_on = None

GITHUB = "https://github.com/hardikguptaofficialgit"
LINKEDIN = "https://www.linkedin.com/in/hardik-gupta-b528072b3"
HANDLES = ("strykerin", "hardik")


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, handle, links FROM personas WHERE handle IN :h").bindparams(
        sa.bindparam("h", value=list(HANDLES), expanding=True))).fetchall()
    for pid, _handle, links in rows:
        try:
            items = json.loads(links or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(items, list):
            continue
        items = [i for i in items if isinstance(i, dict)]
        have = {str(i.get("url", "")).strip().rstrip("/").lower() for i in items}
        changed = False
        if GITHUB.lower() not in have:
            items.append({"label": "GitHub", "url": GITHUB})
            changed = True
        if LINKEDIN.lower() not in have:
            items.append({"label": "LinkedIn", "url": LINKEDIN})
            changed = True
        if changed:
            conn.execute(sa.text("UPDATE personas SET links = :l WHERE id = :i"), {"l": json.dumps(items), "i": pid})


def downgrade() -> None:
    """Leave the links in place. They are the owner's real profiles, not test data."""
    pass
