"""one company per name in a firm, one unfinished analysis per company

Revision ID: 0004
Revises: 0003

Upgrading stops if a firm already has two live companies with the same name: rename or
delete one, then run it again.
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("uq_companies_tenant_name", "companies", ["tenant_id", sa.text("lower(name)")], unique=True,
                    postgresql_where=sa.text("deleted_at IS NULL"), sqlite_where=sa.text("deleted_at IS NULL"))
    op.add_column("jobs", sa.Column("dedupe_key", sa.String(80), nullable=True))
    active = sa.text("status IN ('queued', 'running')")
    op.create_index("uq_jobs_active", "jobs", ["tenant_id", "dedupe_key"], unique=True,
                    postgresql_where=active, sqlite_where=active)


def downgrade() -> None:
    op.drop_index("uq_jobs_active", table_name="jobs")
    op.drop_column("jobs", "dedupe_key")
    op.drop_index("uq_companies_tenant_name", table_name="companies")
