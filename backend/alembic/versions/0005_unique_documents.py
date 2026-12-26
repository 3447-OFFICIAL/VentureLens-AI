"""the same file once per data room

Revision ID: 0005
Revises: 0004

Upgrading stops if a data room already holds two live copies of one file: remove one, then
run it again.
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("uq_documents_company_sha256", "documents", ["company_id", "sha256"], unique=True,
                    postgresql_where=sa.text("deleted_at IS NULL"), sqlite_where=sa.text("deleted_at IS NULL"))


def downgrade() -> None:
    op.drop_index("uq_documents_company_sha256", table_name="documents")
