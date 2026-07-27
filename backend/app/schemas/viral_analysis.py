from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel


class ViralAnalysisResponse(BaseModel):
    id: int
    trend_item_id: int
    hook: Optional[str] = None
    topic: Optional[str] = None
    format_type: Optional[str] = None
    structure: Optional[Any] = None
    emotional_triggers: Optional[Any] = None
    retention_mechanics: Optional[Any] = None
    viral_mechanism: Optional[Any] = None
    adaptation_potential: Optional[Any] = None
    risks: Optional[Any] = None
    summary: Optional[str] = None
    raw_response: Optional[Any] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ViralAnalysisEnqueueResponse(BaseModel):
    analysis_id: int
    trend_item_id: int
    status: str
    message: str
