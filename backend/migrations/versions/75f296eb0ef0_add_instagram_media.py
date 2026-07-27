"""add_instagram_media

Revision ID: 75f296eb0ef0
Revises: 7f2b27efc569
Create Date: 2026-07-15 09:13:29.292446

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "75f296eb0ef0"
down_revision: Union[str, Sequence[str], None] = "7f2b27efc569"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "instagram_media",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("instagram_account_id", sa.Integer(), nullable=False),
        sa.Column("ig_media_id", sa.String(length=64), nullable=False),
        sa.Column("permalink", sa.String(length=2048), nullable=True),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("media_type", sa.String(length=50), nullable=True),
        sa.Column("product_type", sa.String(length=50), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=2048), nullable=True),
        sa.Column("media_url", sa.String(length=2048), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("like_count", sa.BigInteger(), nullable=True),
        sa.Column("comments_count", sa.BigInteger(), nullable=True),
        sa.Column("insights", sa.JSON(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.Column("plays", sa.BigInteger(), nullable=True),
        sa.Column("reach", sa.BigInteger(), nullable=True),
        sa.Column("shares", sa.BigInteger(), nullable=True),
        sa.Column("saves", sa.BigInteger(), nullable=True),
        sa.Column("total_interactions", sa.BigInteger(), nullable=True),
        sa.Column("avg_watch_time", sa.Float(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["instagram_account_id"],
            ["instagram_accounts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "instagram_account_id",
            "ig_media_id",
            name="uq_instagram_media_account_ig_media",
        ),
    )
    op.create_index(op.f("ix_instagram_media_id"), "instagram_media", ["id"], unique=False)
    op.create_index(
        op.f("ix_instagram_media_ig_media_id"),
        "instagram_media",
        ["ig_media_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instagram_media_instagram_account_id"),
        "instagram_media",
        ["instagram_account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instagram_media_media_type"),
        "instagram_media",
        ["media_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instagram_media_product_type"),
        "instagram_media",
        ["product_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instagram_media_published_at"),
        "instagram_media",
        ["published_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instagram_media_workspace_id"),
        "instagram_media",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_instagram_media_workspace_id"), table_name="instagram_media")
    op.drop_index(op.f("ix_instagram_media_published_at"), table_name="instagram_media")
    op.drop_index(op.f("ix_instagram_media_product_type"), table_name="instagram_media")
    op.drop_index(op.f("ix_instagram_media_media_type"), table_name="instagram_media")
    op.drop_index(
        op.f("ix_instagram_media_instagram_account_id"), table_name="instagram_media"
    )
    op.drop_index(op.f("ix_instagram_media_ig_media_id"), table_name="instagram_media")
    op.drop_index(op.f("ix_instagram_media_id"), table_name="instagram_media")
    op.drop_table("instagram_media")