"""content_plan autopublish fields (Ф10.1-b)

Revision ID: 3a308068180b
Revises: bc82f5671e34
Create Date: 2026-08-05 15:47:09.871988

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3a308068180b'
down_revision: Union[str, Sequence[str], None] = 'bc82f5671e34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema (Ф10.1-b: только новые nullable-поля автопостинга)."""
    # --- content_plan_items: поля автопостинга (все nullable) ---
    op.add_column('content_plan_items', sa.Column('media_asset_id', sa.Integer(), nullable=True))
    op.add_column('content_plan_items', sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('content_plan_items', sa.Column('publish_target_id', sa.Integer(), nullable=True))
    op.add_column('content_plan_items', sa.Column('publish_error', sa.Text(), nullable=True))
    op.add_column('content_plan_items', sa.Column('publish_job_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_content_plan_items_media_asset_id'), 'content_plan_items', ['media_asset_id'], unique=False)
    op.create_index(op.f('ix_content_plan_items_scheduled_at'), 'content_plan_items', ['scheduled_at'], unique=False)
    op.create_foreign_key(
        'fk_content_plan_items_publish_job_id', 'content_plan_items', 'publish_jobs',
        ['publish_job_id'], ['id'], ondelete='SET NULL',
    )
    op.create_foreign_key(
        'fk_content_plan_items_media_asset_id', 'content_plan_items', 'media_assets',
        ['media_asset_id'], ['id'], ondelete='SET NULL',
    )

    # --- publish_jobs: связь с пунктом контент-плана (nullable) ---
    op.add_column('publish_jobs', sa.Column('content_plan_item_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_publish_jobs_content_plan_item_id'), 'publish_jobs', ['content_plan_item_id'], unique=False)
    op.create_foreign_key(
        'fk_publish_jobs_content_plan_item_id', 'publish_jobs', 'content_plan_items',
        ['content_plan_item_id'], ['id'], ondelete='SET NULL',
    )


def downgrade() -> None:
    """Downgrade schema (обратно, без затрагивания чужих таблиц)."""
    op.drop_constraint('fk_publish_jobs_content_plan_item_id', 'publish_jobs', type_='foreignkey')
    op.drop_index(op.f('ix_publish_jobs_content_plan_item_id'), table_name='publish_jobs')
    op.drop_column('publish_jobs', 'content_plan_item_id')

    op.drop_constraint('fk_content_plan_items_media_asset_id', 'content_plan_items', type_='foreignkey')
    op.drop_constraint('fk_content_plan_items_publish_job_id', 'content_plan_items', type_='foreignkey')
    op.drop_index(op.f('ix_content_plan_items_scheduled_at'), table_name='content_plan_items')
    op.drop_index(op.f('ix_content_plan_items_media_asset_id'), table_name='content_plan_items')
    op.drop_column('content_plan_items', 'publish_job_id')
    op.drop_column('content_plan_items', 'publish_error')
    op.drop_column('content_plan_items', 'publish_target_id')
    op.drop_column('content_plan_items', 'scheduled_at')
    op.drop_column('content_plan_items', 'media_asset_id')
