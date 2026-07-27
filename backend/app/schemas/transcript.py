# ФАЙЛ: /opt/trendgen/backend/app/schemas/transcript.py
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime

class TranscriptResponse(BaseModel):
    id: int
    trend_item_id: int
    media_asset_id: int
    language: Optional[str]
    text: str
    segments: Optional[List[Dict[str, Any]]]
    duration_seconds: Optional[float]
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class TranscriptUpdate(BaseModel):
    text: str
    segments: List[Dict[str, Any]]