from datetime import date, datetime
from typing import Any, List, Optional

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
    # --- Фаза 4: доп. настройки постинга (privacy/tags/hashtags/…) ---
    publish_extra: Optional[dict[str, Any]] = None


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
    publish_extra: Optional[dict[str, Any]] = None


class ContentPlanItemStatusUpdate(BaseModel):
    status: ContentPlanStatus


class ContentPlanItemFromScriptRequest(BaseModel):
    """Создать пункт плана из готового сценария."""
    planned_date: Optional[date] = None
    platform: Optional[str] = Field(default=None, max_length=50)
    responsible_user_id: Optional[int] = None
    notes: Optional[str] = None
    status: ContentPlanStatus = ContentPlanStatus.selected


class SchedulePublishRequest(BaseModel):
    """Ф10.1 / Фаза 4: поставить пункт контент-плана в очередь на автопубликацию.

    Ф6 (мультиплатформа): опциональный `platform`. Если передан — планируем
    в ЭТУ платформу (пункт «переезжает»: item.platform обновляется, таргет
    валидируется под неё). Если не передан — берётся текущий item.platform
    (обратная совместимость со старым фронтом и автопостингом).
    """
    scheduled_at: datetime
    publish_target_id: int = Field(..., gt=0)
    platform: Optional[str] = Field(default=None, max_length=50)
    media_asset_id: Optional[int] = Field(default=None, gt=0)
    # доп. настройки постинга под платформу (privacy_status/tags/hashtags/share_to_feed/is_short…)
    publish_extra: Optional[dict[str, Any]] = None


class CancelScheduleRequest(BaseModel):
    """Отмена запланированной публикации (возврат в рабочий статус)."""
    to_status: ContentPlanStatus = ContentPlanStatus.ready_to_publish


class ContentPlanItemResponse(ContentPlanItemBase):
    id: int
    workspace_id: int
    # --- Фаза 4: поля автопостинга в ответе (фронт их читает) ---
    scheduled_at: Optional[datetime] = None
    publish_target_id: Optional[int] = None
    media_asset_id: Optional[int] = None
    publish_job_id: Optional[int] = None
    publish_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ContentPlanItemListResponse(BaseModel):
    items: List[ContentPlanItemResponse]
    count: int
    message: str = "ok"
