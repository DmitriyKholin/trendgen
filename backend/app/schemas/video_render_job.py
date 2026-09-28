"""
Схемы для VideoRenderJob (AI-Фабрика faceless-видео).
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# --- Допустимые значения (валидация на уровне API) ---
VideoFormat = Literal[
    "news", "top", "facts", "quotes", "stories", "sport", "review"
]
VideoStyle = Literal["minimal", "neon", "news", "cinema", "meme"]
RenderStatus = Literal[
    "queued",       # создана, ждёт воркер
    "processing",   # render_task в работе (факт: render_task пишет это)
    "tts", "subs", "bg", "composing",  # детальные этапы (на будущее)
    "completed",    # успех (факт: render_task пишет это) — ТЕРМИНАЛЬНЫЙ
    "done",         # алиас-совместимость (план/старые записи)
    "failed",       # ошибка — ТЕРМИНАЛЬНЫЙ
]


class SceneItem(BaseModel):
    """Одна сцена ролика — для превью в UI и для composer'а."""
    index: int
    text: str
    duration: Optional[float] = None          # секунды
    background_path: Optional[str] = None      # путь к фону сцены
    background_query: Optional[str] = None     # поисковый запрос стока
    title: Optional[str] = None                # заголовок-оверлей сцены


class VideoFormatInfo(BaseModel):
    """Описание пресета-формата для витрины на фронте."""
    key: VideoFormat
    label: str
    description: Optional[str] = None
    available: bool = True


class VideoStyleInfo(BaseModel):
    """Описание стиля оформления для витрины на фронте."""
    key: VideoStyle
    label: str
    description: Optional[str] = None
    preview_url: Optional[str] = None


class VideoRenderJobCreate(BaseModel):
    """Запуск рендера. Тема — из ручного ввода / Source / тренда.

    job_id — запустить УЖЕ созданную джобу (из POST /script + PATCH scenes).
    Если задан job_id — остальные поля игнорируются (берём из джобы).
    """
    job_id: Optional[int] = None
    format: Optional[VideoFormat] = None
    style: VideoStyle = "minimal"

    topic: Optional[str] = None
    source_ref: Optional[str] = None
    generated_script_id: Optional[int] = None

    voice: Optional[str] = None
    music_on: bool = True


class VideoRenderJobUpdate(BaseModel):
    """Частичное обновление до старта рендера (правка из UI)."""
    topic: Optional[str] = None
    style: Optional[VideoStyle] = None
    voice: Optional[str] = None
    music_on: Optional[bool] = None
    scenes: Optional[list[SceneItem]] = None


class VideoRenderJobProgress(BaseModel):
    """Обновление прогресса воркером."""
    status: RenderStatus
    progress: int = Field(ge=0, le=100)
    error_message: Optional[str] = None


class BatchRenderItem(BaseModel):
    """Один ролик в пакете: либо готовая джоба (job_id), либо новая (topic)."""
    job_id: Optional[int] = None          # запустить уже созданную (из /script)
    topic: Optional[str] = None           # или создать новую по теме
    format: Optional[VideoFormat] = None
    style: VideoStyle = "minimal"
    voice: Optional[str] = None
    music_on: bool = True


class BatchRenderRequest(BaseModel):
    """Пакетный запуск N роликов (6.4). Лимит 20 — защита воркера."""
    items: list[BatchRenderItem] = Field(..., min_length=1, max_length=20)


class BatchRenderResult(BaseModel):
    """Отчёт по пакету: что поставилось, что упало (best-effort)."""
    queued: list[int]
    failed: list[dict]
    total: int
    queued_count: int


class VideoRenderJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    created_by_user_id: Optional[int] = None
    generated_script_id: Optional[int] = None
    media_asset_id: Optional[int] = None

    format: str
    style: str
    topic: Optional[str] = None
    source_ref: Optional[str] = None
    voice: Optional[str] = None
    music_on: bool

    status: str
    progress: int

    voiceover_path: Optional[str] = None
    subtitles_path: Optional[str] = None
    music_path: Optional[str] = None
    output_path: Optional[str] = None

    scenes: Optional[Any] = None
    background_paths: Optional[Any] = None

    error_message: Optional[str] = None

    created_at: datetime
    updated_at: datetime
