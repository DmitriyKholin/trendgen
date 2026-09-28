"""add video_render_jobs

Revision ID: b20d974d4976
Revises: f0c965cb2be3
Create Date: 2026-08-02 10:54:28.504331

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b20d974d4976'
down_revision: Union[str, Sequence[str], None] = 'f0c965cb2be3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'video_render_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.Column('generated_script_id', sa.Integer(), nullable=True),
        sa.Column('media_asset_id', sa.Integer(), nullable=True),
        sa.Column('format', sa.String(length=30), nullable=False),
        sa.Column('style', sa.String(length=30), nullable=False),
        sa.Column('topic', sa.Text(), nullable=True),
        sa.Column('source_ref', sa.String(length=255), nullable=True),
        sa.Column('voice', sa.String(length=100), nullable=True),
        sa.Column('music_on', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('progress', sa.Integer(), nullable=False),
        sa.Column('voiceover_path', sa.String(length=1024), nullable=True),
        sa.Column('subtitles_path', sa.String(length=1024), nullable=True),
        sa.Column('music_path', sa.String(length=1024), nullable=True),
        sa.Column('output_path', sa.String(length=1024), nullable=True),
        sa.Column('scenes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('background_paths', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['generated_script_id'], ['generated_scripts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['media_asset_id'], ['media_assets.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_video_render_jobs_created_by_user_id'), 'video_render_jobs', ['created_by_user_id'], unique=False)
    op.create_index(op.f('ix_video_render_jobs_format'), 'video_render_jobs', ['format'], unique=False)
    op.create_index(op.f('ix_video_render_jobs_generated_script_id'), 'video_render_jobs', ['generated_script_id'], unique=False)
    op.create_index(op.f('ix_video_render_jobs_id'), 'video_render_jobs', ['id'], unique=False)
    op.create_index(op.f('ix_video_render_jobs_media_asset_id'), 'video_render_jobs', ['media_asset_id'], unique=False)
    op.create_index(op.f('ix_video_render_jobs_status'), 'video_render_jobs', ['status'], unique=False)
    op.create_index(op.f('ix_video_render_jobs_workspace_id'), 'video_render_jobs', ['workspace_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_video_render_jobs_workspace_id'), table_name='video_render_jobs')
    op.drop_index(op.f('ix_video_render_jobs_status'), table_name='video_render_jobs')
    op.drop_index(op.f('ix_video_render_jobs_media_asset_id'), table_name='video_render_jobs')
    op.drop_index(op.f('ix_video_render_jobs_id'), table_name='video_render_jobs')
    op.drop_index(op.f('ix_video_render_jobs_generated_script_id'), table_name='video_render_jobs')
    op.drop_index(op.f('ix_video_render_jobs_format'), table_name='video_render_jobs')
    op.drop_index(op.f('ix_video_render_jobs_created_by_user_id'), table_name='video_render_jobs')
    op.drop_table('video_render_jobs')
