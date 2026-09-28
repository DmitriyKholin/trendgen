"""
PublishJob — задача автопостинга в соцсети.

Одна запись = одна публикация одного медиа на одну платформу.
Статусы: draft / queued / processing / published / failed / needs_review
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.database import Base


class PublishJob(Base):
    __tablename__ = "publish_jobs"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    platform = Column(String(30), nullable=False, index=True)
    target_ref = Column(String(255), nullable=True)

    generated_script_id = Column(
        Integer,
        ForeignKey("generated_scripts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    media_asset_id = Column(
        Integer,
        ForeignKey("media_assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # --- автопостинг (Ф10.1-b): связь с пунктом контент-плана (nullable!) ---
    content_plan_item_id = Column(
        Integer,
        ForeignKey("content_plan_items.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    kind = Column(String(20), nullable=False, default="video")
    title = Column(String(500), nullable=True)
    caption = Column(Text, nullable=True)

    media_path = Column(String(1024), nullable=True)
    media_url = Column(String(2048), nullable=True)

    status = Column(String(30), nullable=False, default="draft", index=True)

    external_id = Column(String(255), nullable=True)
    external_url = Column(String(2048), nullable=True)
    error_message = Column(Text, nullable=True)

    scheduled_at = Column(DateTime(timezone=True), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)

    extra = Column(JSONB, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    workspace = relationship("Workspace")
    created_by = relationship("User")
    generated_script = relationship("GeneratedScript")
    media_asset = relationship("MediaAsset")
    # --- автопостинг (Ф10.1-b) ---
    content_plan_item = relationship("ContentPlanItem", foreign_keys=[content_plan_item_id])
