from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime
from app.schemas.media_asset import MediaAssetResponse
from app.schemas.transcript import TranscriptResponse

TREND_STATUSES = (
    "new", "media_uploaded", "transcribed", "analyzed", 
    "scripts_generated", "selected", "rejected", "in_production", "published"
)

TrendStatus = Literal[
    "new", "media_uploaded", "transcribed", "analyzed", 
    "scripts_generated", "selected", "rejected", "in_production", "published"
]

class TrendMetrics(BaseModel):
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    author_followers_count: int = 0

class TrendItemCreate(BaseModel):
    source_type: str = "manual"
    workspace_id: int
    platform: str
    url: str
    author: Optional[str] = "Unknown"
    caption: Optional[str] = None
    published_at: Optional[datetime] = None
    metrics: Optional[TrendMetrics] = None

class TrendItemResponse(BaseModel):
    id: int
    workspace_id: int
    platform: str
    source_type: str
    auto_selected: bool = False
    auto_pipeline_status: Optional[str] = None
    url: str
    author_username: Optional[str]
    caption: Optional[str]
    visual_description: Optional[str] = None
    thumbnail_url: Optional[str] = None
    source_id: Optional[int] = None
    published_at: Optional[datetime]

    views: int
    likes: int
    comments: int
    shares: int
    saves: int
    author_followers_count: int

    trend_score: float
    status: str
    created_at: datetime
    updated_at: datetime

    # Разбивка trend_score по компонентам (Шаг 3.3). Nullable.
    trend_score_breakdown: Optional[dict] = None

    # Creator baseline (Шаг 3.2). Nullable: если статы автора нет — остаётся None.
    creator_avg_views: Optional[float] = None
    views_vs_creator_baseline: Optional[float] = None

    class Config:
        from_attributes = True

class TrendItemDetailResponse(TrendItemResponse):
    media_assets: List[MediaAssetResponse] = []
    transcripts: List[TranscriptResponse] = []

class TrendItemListItem(BaseModel):
    id: int
    workspace_id: int
    platform: str
    source_type: str = "manual"
    auto_selected: bool = False
    auto_pipeline_status: Optional[str] = None
    url: str
    author_username: Optional[str] = None
    thumbnail_url: Optional[str] = None
    source_id: Optional[int] = None
    views: int = 0
    likes: int = 0
    comments: int = 0
    published_at: Optional[datetime] = None
    created_at: datetime
    trend_score: float = 0.0
    status: str = "new"
    hook: Optional[str] = None
    topic: Optional[str] = None
    has_transcript: bool = False
    has_analysis: bool = False
    has_scripts: bool = False

    # Разбивка trend_score по компонентам (Шаг 3.3). Nullable.
    trend_score_breakdown: Optional[dict] = None

    # Creator baseline (Шаг 3.2). Nullable.
    creator_avg_views: Optional[float] = None
    views_vs_creator_baseline: Optional[float] = None

    class Config:
        from_attributes = True

class TrendItemListResponse(BaseModel):
    items: List[TrendItemListItem]
    total: int
    limit: int
    offset: int

class TrendItemStatusUpdate(BaseModel):
    status: TrendStatus

class TrendItemStatusResponse(BaseModel):
    id: int
    status: str
    message: str = "Статус обновлён"
