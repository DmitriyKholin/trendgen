from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class CreatorStatsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    platform: str
    author_username: str

    videos_count: int

    avg_views: float
    median_views: float

    avg_likes: float
    avg_comments: float
    avg_engagement_rate: float

    growth_rate: Optional[float] = None
    followers_count: Optional[int] = None

    last_recalculated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
