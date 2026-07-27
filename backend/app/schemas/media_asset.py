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

    # url не хранится в БД — собираем из storage_path
    @computed_field
    @property
    def url(self) -> str:
        return f"/files/{self.storage_path}"

    class Config:
        from_attributes = True