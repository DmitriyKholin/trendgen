"""
VideoRenderJob — задача рендера faceless-видео (Ветка 2, AI-Фабрика).

Одна запись = один прогон конвейера:
Тема → LLM-скрипт → TTS → субтитры → фон → музыка → ffmpeg-сборка → .mp4 → MediaAsset.

Трекинг для UI: этап (status), процент (progress), пути к промежуточным
артефактам, JSON сцен для превью, ссылка на итоговый MediaAsset.

status: queued → processing → completed | failed (этапы tts/subs/bg/composing — на будущее)
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.database import Base


class VideoRenderJob(Base):
    __tablename__ = "video_render_jobs"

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

    # --- Входные параметры конвейера ---
    # format: новости / топы / факты / цитаты / истории / спорт / разборы
    format = Column(String(30), nullable=False, index=True)
    # style: minimal / neon / news / cinema / meme
    style = Column(String(30), nullable=False, default="minimal")
    topic = Column(Text, nullable=True)
    # source_ref: откуда взята тема (Режим B/мост из тренда): "trend:123", "source:5", "manual"
    source_ref = Column(String(255), nullable=True)
    voice = Column(String(100), nullable=True)
    music_on = Column(Boolean, nullable=False, default=True)

    # --- Прогресс ---
    status = Column(String(30), nullable=False, default="queued", index=True)
    progress = Column(Integer, nullable=False, default=0)

    # --- Артефакты рендера (пути на диске) ---
    voiceover_path = Column(String(1024), nullable=True)
    subtitles_path = Column(String(1024), nullable=True)
    music_path = Column(String(1024), nullable=True)
    output_path = Column(String(1024), nullable=True)

    # scenes: JSON-список сцен (фон/текст/тайминги) для превью в UI
    scenes = Column(JSONB, nullable=True)
    # background_paths: JSON-список путей к фоновым видео/картинкам
    background_paths = Column(JSONB, nullable=True)

    error_message = Column(Text, nullable=True)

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
