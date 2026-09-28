"""
Схемы для PublishJob (автопостинг).
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# Допустимые платформы и статусы (валидация на уровне API)
Platform = Literal["telegram", "youtube", "instagram", "tiktok"]
JobStatus = Literal[
    "draft", "queued", "processing", "published", "failed", "needs_review"
]
JobKind = Literal["video", "photo", "text"]


class PublishJobCreate(BaseModel):
    """Создание задачи на публикацию."""
    platform: Platform
    target_ref: Optional[str] = None

    generated_script_id: Optional[int] = None
    media_asset_id: Optional[int] = None

    kind: JobKind = "video"
    title: Optional[str] = None
    caption: Optional[str] = None

    media_path: Optional[str] = None
    media_url: Optional[str] = None

    # Ф5.3: хэштеги отдельным полем (в БД колонки нет — уедут в extra["hashtags"])
    hashtags: list[str] = Field(default_factory=list)

    scheduled_at: Optional[datetime] = None
    extra: Optional[dict[str, Any]] = None


class PublishJobUpdate(BaseModel):
    """Частичное обновление (например, правка подписи до публикации)."""
    target_ref: Optional[str] = None
    title: Optional[str] = None
    caption: Optional[str] = None
    media_path: Optional[str] = None
    media_url: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    extra: Optional[dict[str, Any]] = None


class PublishJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    created_by_user_id: Optional[int] = None

    platform: str
    target_ref: Optional[str] = None

    generated_script_id: Optional[int] = None
    media_asset_id: Optional[int] = None

    kind: str
    title: Optional[str] = None
    caption: Optional[str] = None

    media_path: Optional[str] = None
    media_url: Optional[str] = None

    status: str
    external_id: Optional[str] = None
    external_url: Optional[str] = None
    error_message: Optional[str] = None

    scheduled_at: Optional[datetime] = None
    published_at: Optional[datetime] = None
    extra: Optional[dict[str, Any]] = None

    created_at: datetime
    updated_at: datetime
