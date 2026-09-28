"""add schedule control fields (priority, error_count, max_errors, jitter)

Revision ID: a1b2c3d4e5f6
Revises: fcbed54e4a42
Create Date: 2026-07-27 09:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f6"
down_revision = "fcbed54e4a42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "source_schedules",
        sa.Column("priority", sa.Integer(), server_default="100", nullable=False),
    )
    op.add_column(
        "source_schedules",
        sa.Column("error_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "source_schedules",
        sa.Column("max_errors", sa.Integer(), server_default="5", nullable=False),
    )
    op.add_column(
        "source_schedules",
        sa.Column("jitter_seconds", sa.Integer(), server_default="60", nullable=False),
    )
    op.create_index(
        "ix_source_schedules_next_run_at",
        "source_schedules",
        ["next_run_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_source_schedules_next_run_at", table_name="source_schedules")
    op.drop_column("source_schedules", "jitter_seconds")
    op.drop_column("source_schedules", "max_errors")
    op.drop_column("source_schedules", "error_count")
    op.drop_column("source_schedules", "priority")
