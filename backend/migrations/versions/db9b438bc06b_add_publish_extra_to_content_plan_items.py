"""add publish_extra to content_plan_items

Revision ID: db9b438bc06b
Revises: daf10d19497c
Create Date: 2026-08-09 15:45:58.832374

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'db9b438bc06b'
down_revision: Union[str, Sequence[str], None] = 'daf10d19497c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'content_plan_items',
        sa.Column('publish_extra', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('content_plan_items', 'publish_extra')
