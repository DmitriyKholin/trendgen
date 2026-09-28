from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel


class InstagramAccountResponse(BaseModel):
    id: int
    workspace_id: int
    ig_user_id: str
    username: Optional[str] = None
    page_id: Optional[str] = None
    page_name: Optional[str] = None
    expires_at: Optional[datetime] = None
    permissions: Optional[Any] = None
    profile_picture_url: Optional[str] = None
    followers_count: Optional[int] = None
    is_active: bool
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class InstagramOAuthStartResponse(BaseModel):
    authorize_url: str
    workspace_id: int
    message: str = "Открой authorize_url для подключения Instagram"


class InstagramOAuthCallbackResult(BaseModel):
    ok: bool
    account_id: Optional[int] = None
    username: Optional[str] = None
    message: str


# ---- ToDo 11.4: own media / reels ----

class InstagramMediaResponse(BaseModel):
    id: int
    workspace_id: int
    instagram_account_id: int
    ig_media_id: str
    permalink: Optional[str] = None
    caption: Optional[str] = None
    media_type: Optional[str] = None
    product_type: Optional[str] = None
    thumbnail_url: Optional[str] = None
    media_url: Optional[str] = None
    published_at: Optional[datetime] = None
    like_count: Optional[int] = None
    comments_count: Optional[int] = None
    insights: Optional[Any] = None
    plays: Optional[int] = None
    reach: Optional[int] = None
    shares: Optional[int] = None
    saves: Optional[int] = None
    total_interactions: Optional[int] = None
    avg_watch_time: Optional[float] = None
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class InstagramMediaListResponse(BaseModel):
    items: List[InstagramMediaResponse]
    total: int
    limit: int
    offset: int


class InstagramSyncEnqueueResponse(BaseModel):
    account_id: int
    status: str
    message: str
    task_id: Optional[str] = None


class InstagramSyncStatusResponse(BaseModel):
    account_id: int
    last_synced_at: Optional[datetime] = None
    media_count: int
    message: str = "ok"


# ---- ToDo 12.2: internal benchmarks ----

class InstagramBenchmarksResponse(BaseModel):
    """
    Внутренние бенчмарки аккаунта/воркспейса.
    10k views для одного — провал, для другого — успех.
    """
    workspace_id: int
    instagram_account_id: Optional[int] = None
    username: Optional[str] = None
    product_type: Optional[str] = None
    days: Optional[int] = None

    media_count: int = 0
    sample_size: int = 0  # сколько media с plays != null

    # averages
    avg_views: Optional[float] = None       # plays
    avg_likes: Optional[float] = None
    avg_comments: Optional[float] = None
    avg_saves: Optional[float] = None
    avg_shares: Optional[float] = None
    avg_reach: Optional[float] = None
    avg_total_interactions: Optional[float] = None
    avg_watch_time: Optional[float] = None
    avg_engagement_rate: Optional[float] = None  # % interactions/plays

    # thresholds «хороший результат» (percentile)
    p50_views: Optional[float] = None
    p75_views: Optional[float] = None
    p90_views: Optional[float] = None

    # followers
    followers_count: Optional[int] = None
    # без истории снапшотов средний рост недоступен
    avg_follower_growth: Optional[float] = None
    follower_growth_note: Optional[str] = None

    message: str = "ok"

# ---- Шаг 2.4: Hashtag Search ----

class HashtagMediaItem(BaseModel):
    ig_media_id: str
    caption: Optional[str] = None
    media_type: Optional[str] = None
    permalink: Optional[str] = None
    media_url: Optional[str] = None
    like_count: Optional[int] = None
    comments_count: Optional[int] = None
    published_at: Optional[datetime] = None


class HashtagLimitInfo(BaseModel):
    """Состояние лимита Meta: 30 уникальных хэштегов / 7 дней на IG-user."""
    limit: int = 30
    used: int = 0
    remaining: int = 30
    window_days: int = 7
    reset_at: Optional[int] = None  # unix-ts освобождения ближайшего слота


class HashtagSearchResponse(BaseModel):
    hashtag: str
    hashtag_id: Optional[str] = None
    edge: str = "top_media"
    items: List[HashtagMediaItem] = []
    paging_after: Optional[str] = None
    was_cached_tag: bool = False  # тег уже был в окне -> квота не потрачена
    limit_info: Optional[HashtagLimitInfo] = None
    message: str = "ok"


class HashtagLimitResponse(BaseModel):
    """Ответ отдельного эндпоинта статуса лимита."""
    account_id: int
    ig_user_id: str
    limit_info: HashtagLimitInfo
