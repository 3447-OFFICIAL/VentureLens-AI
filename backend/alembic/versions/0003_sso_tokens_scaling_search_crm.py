"""sso, tokens, shared rate limits, embeddings, crm

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26 02:26:02.500378

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: str | Sequence[str] | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('rate_hits',
    sa.Column('key', sa.String(length=400), nullable=False),
    sa.Column('at', sa.Float(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rate_hits_key'), 'rate_hits', ['key'], unique=False)
    op.create_table('api_tokens',
    sa.Column('tenant_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_api_tokens_tenant_id'), 'api_tokens', ['tenant_id'], unique=False)
    op.create_table('report_links',
    sa.Column('tenant_id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_report_links_tenant_id'), 'report_links', ['tenant_id'], unique=False)
    op.create_index(op.f('ix_report_links_company_id'), 'report_links', ['company_id'], unique=False)
    op.add_column('metrics', sa.Column('source', sa.String(length=10), nullable=False, server_default='firm'))
    op.create_table('integrations',
    sa.Column('provider', sa.String(length=20), nullable=False),
    sa.Column('secret', sa.Text(), nullable=False),
    sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.Uuid(), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'provider')
    )
    op.create_index(op.f('ix_integrations_tenant_id'), 'integrations', ['tenant_id'], unique=False)
    op.add_column('chunks', sa.Column('embedding', sa.JSON(), nullable=True))
    op.add_column('chunks', sa.Column('embedding_model', sa.String(length=60), nullable=True))
    op.add_column('users', sa.Column('sso_subject', sa.String(length=300), nullable=True))
    op.create_unique_constraint('uq_users_sso_subject', 'users', ['sso_subject'])
    firm = "tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid"
    op.execute("ALTER TABLE integrations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE integrations FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY firm_isolation ON integrations USING ({firm}) WITH CHECK ({firm})")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('metrics', 'source')
    op.drop_index(op.f('ix_report_links_company_id'), table_name='report_links')
    op.drop_index(op.f('ix_report_links_tenant_id'), table_name='report_links')
    op.drop_table('report_links')
    op.drop_constraint('uq_users_sso_subject', 'users', type_='unique')
    op.drop_column('users', 'sso_subject')
    op.drop_column('chunks', 'embedding_model')
    op.drop_column('chunks', 'embedding')
    op.drop_index(op.f('ix_integrations_tenant_id'), table_name='integrations')
    op.drop_table('integrations')
    op.drop_index(op.f('ix_api_tokens_tenant_id'), table_name='api_tokens')
    op.drop_table('api_tokens')
    op.drop_index(op.f('ix_rate_hits_key'), table_name='rate_hits')
    op.drop_table('rate_hits')
