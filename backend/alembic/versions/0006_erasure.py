"""let an owner erase their whole firm, history included

Revision ID: 0006
Revises: 0005

The history tables still refuse every change, except removing the rows of the one firm a
transaction has named for erasure.
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

REFUSE = "RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;"


def _forbid_change(body: str) -> None:
    op.execute("CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS "
               f"$$ BEGIN {body} END $$")


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    _forbid_change("IF TG_OP = 'DELETE' THEN "
                   "IF current_setting('app.erasing_tenant', true) = OLD.tenant_id::text THEN RETURN OLD; END IF; "
                   f"END IF; {REFUSE}")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _forbid_change(REFUSE)
