"""link_scripts_to_instagram_media_and_benchmarks

Revision ID: 32874664e453
Revises: 75f296eb0ef0
Create Date: 2026-07-16 13:06:03.502397

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '32874664e453'
down_revision: Union[str, Sequence[str], None] = '75f296eb0ef0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "generated_scripts",
        sa.Column("instagram_media_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "generated_scripts",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_generated_scripts_instagram_media_id"),
        "generated_scripts",
        ["instagram_media_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_generated_scripts_published_at"),
        "generated_scripts",
        ["published_at"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_generated_scripts_instagram_media_id",
        "generated_scripts",
        "instagram_media",
        ["instagram_media_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_generated_scripts_instagram_media_id",
        "generated_scripts",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_generated_scripts_published_at"),
        table_name="generated_scripts",
    )
    op.drop_index(
        op.f("ix_generated_scripts_instagram_media_id"),
        table_name="generated_scripts",
    )
    op.drop_column("generated_scripts", "published_at")
    op.drop_column("generated_scripts", "instagram_media_id")
