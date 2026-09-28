from pydantic import BaseModel, computed_field
from typing import Optional
from datetime import datetime

class MediaAssetResponse(BaseModel):
    id: int
    workspace_id: int
    trend_item_id: Optional[int]
    file_type: str
    mime_type: str
    file_name: str
    storage_path: str
    duration_seconds: Optional[float]
    size_bytes: int
    created_at: datetime
    file_deleted_at: Optional[datetime] = None

    # url не хранится в БД — собираем из storage_path
    @computed_field
    @property
    def url(self) -> str:
        return f"/files/{self.storage_path}"

    # Доступен ли ещё файл для скачивания
    @computed_field
    @property
    def is_available(self) -> bool:
        return self.file_deleted_at is None

    class Config:
        from_attributes = True