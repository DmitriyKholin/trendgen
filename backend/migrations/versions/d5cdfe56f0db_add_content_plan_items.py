"""add_content_plan_items

Revision ID: d5cdfe56f0db
Revises: 32874664e453
Create Date: 2026-07-16 15:37:04.809709

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d5cdfe56f0db"
down_revision: Union[str, Sequence[str], None] = "32874664e453"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "content_plan_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("generated_script_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column(
            "platform",
            sa.String(length=50),
            nullable=False,
            server_default="instagram",
        ),
        sa.Column("planned_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "idea",
                "selected",
                "script_ready",
                "recording",
                "editing",
                "ready_to_publish",
                "published",
                "analyzed",
                name="content_plan_status",
                native_enum=False,
            ),
            nullable=False,
            server_default="idea",
        ),
        sa.Column("responsible_user_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("published_url", sa.String(length=2048), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
            ["generated_script_id"],
            ["generated_scripts.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["responsible_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_content_plan_items_generated_script_id"),
        "content_plan_items",
        ["generated_script_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_id"),
        "content_plan_items",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_planned_date"),
        "content_plan_items",
        ["planned_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_platform"),
        "content_plan_items",
        ["platform"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_published_at"),
        "content_plan_items",
        ["published_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_responsible_user_id"),
        "content_plan_items",
        ["responsible_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_status"),
        "content_plan_items",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_plan_items_workspace_id"),
        "content_plan_items",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_content_plan_items_workspace_id"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_status"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_responsible_user_id"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_published_at"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_platform"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_planned_date"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_id"),
        table_name="content_plan_items",
    )
    op.drop_index(
        op.f("ix_content_plan_items_generated_script_id"),
        table_name="content_plan_items",
    )
    op.drop_table("content_plan_items")