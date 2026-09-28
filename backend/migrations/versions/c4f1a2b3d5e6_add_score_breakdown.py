"""add score_breakdown to trend_items

Revision ID: c4f1a2b3d5e6
Revises: b308528588c1
Create Date: 2025-01-01 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c4f1a2b3d5e6"
down_revision = "b308528588c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trend_items",
        sa.Column("score_breakdown", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("trend_items", "score_breakdown")
