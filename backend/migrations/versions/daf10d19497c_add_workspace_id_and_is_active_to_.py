"""add workspace_id and is_active to youtube_accounts

Revision ID: daf10d19497c
Revises: 3a308068180b
Create Date: 2026-08-07 17:08:33.030283

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'daf10d19497c'
down_revision: Union[str, Sequence[str], None] = '3a308068180b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Ф0.1: только youtube_accounts. Чужой дребезг по source_schedules убран вручную.
    op.add_column(
        'youtube_accounts',
        sa.Column('workspace_id', sa.Integer(), nullable=True),
    )
    op.add_column(
        'youtube_accounts',
        sa.Column(
            'is_active',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('true'),
        ),
    )
    op.create_index(
        op.f('ix_youtube_accounts_workspace_id'),
        'youtube_accounts',
        ['workspace_id'],
        unique=False,
    )
    op.create_foreign_key(
        'fk_youtube_accounts_workspace_id',
        'youtube_accounts',
        'workspaces',
        ['workspace_id'],
        ['id'],
        ondelete='CASCADE',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        'fk_youtube_accounts_workspace_id',
        'youtube_accounts',
        type_='foreignkey',
    )
    op.drop_index(
        op.f('ix_youtube_accounts_workspace_id'),
        table_name='youtube_accounts',
    )
    op.drop_column('youtube_accounts', 'is_active')
    op.drop_column('youtube_accounts', 'workspace_id')
