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


class SourceScheduleCreate(SourceScheduleBase):
    pass


class SourceScheduleUpdate(BaseModel):
    interval_minutes: Optional[int] = None
    cron: Optional[str] = None
    is_enabled: Optional[bool] = None


class SourceScheduleResponse(SourceScheduleBase):
    id: int
    source_id: int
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
