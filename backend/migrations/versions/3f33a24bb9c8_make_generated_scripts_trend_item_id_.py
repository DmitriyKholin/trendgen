"""make generated_scripts.trend_item_id nullable

Revision ID: 3f33a24bb9c8
Revises: b20d974d4976
Create Date: 2026-08-02 11:20:17.734342

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3f33a24bb9c8'
down_revision: Union[str, Sequence[str], None] = 'b20d974d4976'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        'generated_scripts', 'trend_item_id',
        existing_type=sa.INTEGER(),
        nullable=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column(
        'generated_scripts', 'trend_item_id',
        existing_type=sa.INTEGER(),
        nullable=False,
    )
