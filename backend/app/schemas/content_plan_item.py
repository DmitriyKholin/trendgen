from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.content_plan_item import ContentPlanStatus


class ContentPlanItemBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    platform: str = Field(default="instagram", max_length=50)
    planned_date: Optional[date] = None
    status: ContentPlanStatus = ContentPlanStatus.idea
    responsible_user_id: Optional[int] = None
    notes: Optional[str] = None
    published_url: Optional[str] = Field(default=None, max_length=2048)
    published_at: Optional[datetime] = None
    generated_script_id: Optional[int] = None


class ContentPlanItemCreate(ContentPlanItemBase):
    workspace_id: int


class ContentPlanItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=500)
    platform: Optional[str] = Field(default=None, max_length=50)
    planned_date: Optional[date] = None
    status: Optional[ContentPlanStatus] = None
    responsible_user_id: Optional[int] = None
    notes: Optional[str] = None
    published_url: Optional[str] = Field(default=None, max_length=2048)
    published_at: Optional[datetime] = None
    generated_script_id: Optional[int] = None


class ContentPlanItemStatusUpdate(BaseModel):
    status: ContentPlanStatus


class ContentPlanItemFromScriptRequest(BaseModel):
    """Создать пункт плана из готового сценария."""
    planned_date: Optional[date] = None
    platform: Optional[str] = Field(default=None, max_length=50)
    responsible_user_id: Optional[int] = None
    notes: Optional[str] = None
    status: ContentPlanStatus = ContentPlanStatus.selected


class ContentPlanItemResponse(ContentPlanItemBase):
    id: int
    workspace_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ContentPlanItemListResponse(BaseModel):
    items: List[ContentPlanItemResponse]
    count: int
    message: str = "ok"
