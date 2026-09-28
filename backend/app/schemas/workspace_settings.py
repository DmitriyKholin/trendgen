"""Pydantic-схемы для WorkspaceSettings (авто-pipeline, Шаг 3.4/3.5)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class WorkspaceSettingsOut(BaseModel):
    """Полное состояние настроек воркспейса (то, что отдаём фронту)."""
    workspace_id: int
    auto_pipeline_enabled: bool
    auto_pipeline_threshold: float
    auto_pipeline_brand_profile_id: int | None
    auto_pipeline_max_videos: int
    auto_pipeline_ideas_per_video: int

    class Config:
        from_attributes = True


class WorkspaceSettingsUpdate(BaseModel):
    """Частичное обновление настроек (все поля опциональны)."""
    auto_pipeline_enabled: bool | None = None
    auto_pipeline_threshold: float | None = Field(default=None, ge=0, le=100)
    auto_pipeline_brand_profile_id: int | None = None
    auto_pipeline_max_videos: int | None = Field(default=None, ge=1, le=3)
    auto_pipeline_ideas_per_video: int | None = Field(default=None, ge=1, le=10)
