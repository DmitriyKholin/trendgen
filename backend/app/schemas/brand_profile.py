from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel


class BrandProfileBase(BaseModel):
    name: str
    tone_of_voice: Optional[str] = None
    target_audience: Optional[str] = None
    niche: Optional[str] = None
    products: Optional[Any] = None
    content_goals: Optional[Any] = None
    forbidden_topics: Optional[Any] = None
    preferred_formats: Optional[Any] = None
    language: Optional[str] = None


class BrandProfileCreate(BrandProfileBase):
    workspace_id: int


class BrandProfileUpdate(BaseModel):
    name: Optional[str] = None
    tone_of_voice: Optional[str] = None
    target_audience: Optional[str] = None
    niche: Optional[str] = None
    products: Optional[Any] = None
    content_goals: Optional[Any] = None
    forbidden_topics: Optional[Any] = None
    preferred_formats: Optional[Any] = None
    language: Optional[str] = None


class BrandProfileResponse(BrandProfileBase):
    id: int
    workspace_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
