"""add source_id and thumbnail_url to trend_items

Revision ID: fcbed54e4a42
Revises: 50bfdd9eee18
Create Date: 2026-07-29 13:09:22.316709

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fcbed54e4a42'
down_revision: Union[str, Sequence[str], None] = '50bfdd9eee18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1) thumbnail_url — превью ролика (nullable, безопасно для существующих строк)
    op.add_column(
        "trend_items",
        sa.Column("thumbnail_url", sa.String(length=2048), nullable=True),
    )

    # 2) source_id — связь ролика с источником (nullable + ondelete SET NULL,
    #    чтобы удаление источника НЕ удаляло уже собранные тренды)
    op.add_column(
        "trend_items",
        sa.Column("source_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_trend_items_source_id",
        "trend_items",
        ["source_id"],
    )
    op.create_foreign_key(
        "fk_trend_items_source_id_sources",
        "trend_items",
        "sources",
        ["source_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "fk_trend_items_source_id_sources",
        "trend_items",
        type_="foreignkey",
    )
    op.drop_index("ix_trend_items_source_id", table_name="trend_items")
    op.drop_column("trend_items", "source_id")
    op.drop_column("trend_items", "thumbnail_url")
