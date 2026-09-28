from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional, List


class YouTubeAccountBase(BaseModel):
    channel_id: Optional[str] = None
    channel_name: Optional[str] = None


class YouTubeAccountResponse(YouTubeAccountBase):
    id: int
    user_id: int
    workspace_id: Optional[int] = None
    is_active: bool = True
    token_expires_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class YouTubeOAuthStartResponse(BaseModel):
    authorize_url: str


# --- НОВЫЕ СХЕМЫ ДЛЯ АНАЛИТИКИ ---

class YouTubeChannelStats(BaseModel):
    viewCount: str = "0"
    subscriberCount: str = "0"
    videoCount: str = "0"


class YouTubeVideoStat(BaseModel):
    id: str
    title: str
    published_at: str
    thumbnail_url: str
    view_count: str = "0"
    like_count: str = "0"
    comment_count: str = "0"


class YouTubeAnalyticsResponse(BaseModel):
    channel_stats: YouTubeChannelStats
    recent_videos: List[YouTubeVideoStat]
