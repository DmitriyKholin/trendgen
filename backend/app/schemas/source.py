from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Any, Dict
from datetime import datetime


# ---------------------------------------------------------------------------
# Допустимые типы источников
# ---------------------------------------------------------------------------
SOURCE_TYPES = (
    "instagram_profile",
    "instagram_hashtag",
    "youtube_channel",
    "youtube_search",
    "telegram_channel",
    "tiktok_profile",
    "manual_collection",
)

SourceType = Literal[
    "instagram_profile",
    "instagram_hashtag",
    "youtube_channel",
    "youtube_search",
    "telegram_channel",
    "tiktok_profile",
    "manual_collection",
]

SOURCE_STATUSES = ("active", "paused", "error")
SourceStatus = Literal["active", "paused", "error"]


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------
class SourceScheduleBase(BaseModel):
    interval_minutes: int = 1440
    cron: Optional[str] = None
    is_enabled: bool = True
    priority: int = 100
    max_errors: int = 5
    jitter_seconds: int = 60


class SourceScheduleCreate(SourceScheduleBase):
    pass


class SourceScheduleUpdate(BaseModel):
    interval_minutes: Optional[int] = None
    cron: Optional[str] = None
    is_enabled: Optional[bool] = None
    priority: Optional[int] = None
    max_errors: Optional[int] = None
    jitter_seconds: Optional[int] = None


class SourceScheduleResponse(SourceScheduleBase):
    id: int
    source_id: int
    error_count: int = 0
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------
class SourceAccountBase(BaseModel):
    platform: str
    external_id: Optional[str] = None
    username: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None
    is_active: bool = True


class SourceAccountCreate(SourceAccountBase):
    pass


class SourceAccountUpdate(BaseModel):
    platform: Optional[str] = None
    external_id: Optional[str] = None
    username: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class SourceAccountResponse(SourceAccountBase):
    id: int
    source_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Source
# ---------------------------------------------------------------------------
class SourceCreate(BaseModel):
    workspace_id: int
    source_type: SourceType
    title: str = Field(..., min_length=1, max_length=255)
    query: Optional[str] = None
    url: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    is_active: bool = True

    # Опциональное расписание, можно создать сразу вместе с источником
    schedule: Optional[SourceScheduleCreate] = None


class SourceUpdate(BaseModel):
    source_type: Optional[SourceType] = None
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    query: Optional[str] = None
    url: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    status: Optional[SourceStatus] = None


class SourceResponse(BaseModel):
    id: int
    workspace_id: int
    source_type: str
    title: str
    query: Optional[str] = None
    url: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    is_active: bool
    status: str
    last_error: Optional[str] = None
    last_checked_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SourceDetailResponse(SourceResponse):
    accounts: List[SourceAccountResponse] = []
    schedules: List[SourceScheduleResponse] = []


class SourceListItem(BaseModel):
    id: int
    workspace_id: int
    source_type: str
    title: str
    query: Optional[str] = None
    url: Optional[str] = None
    is_active: bool = True
    status: str = "active"
    last_checked_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SourceListResponse(BaseModel):
    items: List[SourceListItem]
    total: int
    limit: int
    offset: int


class SourceStatusUpdate(BaseModel):
    status: SourceStatus


class SourceStatusResponse(BaseModel):
    id: int
    status: str
    message: str = "Статус обновлён"

# ---------------------------------------------------------------------------
# Telegram: привязка session / парсинг / пост-в-сценарий
# ---------------------------------------------------------------------------
from app.services.providers.base import ProfileData, ItemData  # noqa: E402


class TelegramLinkSessionRequest(BaseModel):
    """Разовая привязка session string (уже полученной из CLI) к источнику."""
    session_string: str = Field(..., min_length=10, description="Telethon StringSession (plain)")


class TelegramLinkSessionResponse(BaseModel):
    ok: bool = True
    message: str = "Session привязана к источнику"


class TelegramFetchResponse(BaseModel):
    """Результат реального парсинга канала."""
    profile: ProfileData
    items_count: int = Field(..., description="Сколько постов получено")
    items: list[ItemData] = Field(default_factory=list, description="Полученные посты (превью)")


class TelegramPostToScriptRequest(BaseModel):
    """Фича «пост → сценарий»: ссылка вида t.me/channel/123."""
    url: str = Field(..., description="Ссылка на конкретный пост t.me/<channel>/<id>")


class TelegramPostToScriptResponse(BaseModel):
    item: ItemData

class TelegramImportPostRequest(BaseModel):
    """Импорт поста как тренд: ссылка вида t.me/channel/123."""
    url: str = Field(..., description="Ссылка на конкретный пост t.me/<channel>/<id>")


class TelegramImportPostResponse(BaseModel):
    """Результат импорта поста в тренды."""
    ok: bool = True
    trend_item_id: int = Field(..., description="ID созданного (или существующего) TrendItem")
    url: str = Field(..., description="URL импортированного поста")
    already_existed: bool = Field(False, description="True, если пост уже был импортирован ранее")
    message: str = "Пост импортирован"


# ---------------------------------------------------------------------------
# Videos источника (ролики, подтянутые синхронизацией -> TrendItem)
# ---------------------------------------------------------------------------
class SourceVideoItem(BaseModel):
    id: int
    url: str
    platform: str
    author_username: Optional[str] = None
    caption: Optional[str] = None
    thumbnail_url: Optional[str] = None
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    trend_score: float = 0.0
    status: str = "new"
    published_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SourceVideoListResponse(BaseModel):
    items: List[SourceVideoItem]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Ручной запуск синхронизации источника (Шаг 3.1)
# ---------------------------------------------------------------------------
class SourceSyncResponse(BaseModel):
    ok: bool = True
    source_id: int
    task_id: Optional[str] = None
    message: str = "Синхронизация поставлена в очередь"
