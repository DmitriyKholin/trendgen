from sqlalchemy import (
    Column,
    Integer,
    Float,
    Boolean,
    ForeignKey,
    DateTime,
    func,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class WorkspaceSettings(Base):
    """Настройки воркспейса. 1-к-1 с Workspace.

    Пока хранит конфиг авто-pipeline (Шаг 3.4). В будущем сюда лягут
    прочие per-workspace настройки, чтобы не раздувать таблицу workspaces.
    """

    __tablename__ = "workspace_settings"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    # --- Авто-pipeline (Шаг 3.4) ---
    # По умолчанию ВЫКЛЮЧЕНО. Юзер осознанно включает сам.
    auto_pipeline_enabled = Column(
        Boolean, default=False, server_default="false", nullable=False
    )

    # Порог trend_score (0..100). Ролик выше порога -> кандидат на авто-обработку.
    auto_pipeline_threshold = Column(
        Float, default=75.0, server_default="75", nullable=False
    )

    # Какой бренд-профиль использовать в авто-режиме.
    # NULL -> берём первый доступный (или pipeline не стартует, если бренда нет).
    auto_pipeline_brand_profile_id = Column(
        Integer,
        ForeignKey("brand_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Сколько РАЗНЫХ роликов в день брать в авто-обработку (1..3).
    # Это же = число скачиваний RapidAPI/день на воркспейс.
    auto_pipeline_max_videos = Column(
        Integer, default=1, server_default="1", nullable=False
    )

    # Сколько адаптаций+сценариев генерить на КАЖДЫЙ ролик (как в ручном = 3).
    auto_pipeline_ideas_per_video = Column(
        Integer, default=3, server_default="3", nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    workspace = relationship("Workspace", back_populates="settings")
