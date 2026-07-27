from pydantic import BaseModel, Field, model_validator
from typing import List, Optional
from datetime import datetime

class AdaptationIdeaBase(BaseModel):
    niche: Optional[str] = None
    target_audiences: Optional[List[str]] = None
    tone_of_voice: Optional[str] = None
    video_type: Optional[str] = None
    geo: Optional[str] = None
    folder: str
    title: str
    description: str
    risks: Optional[str] = None

class AdaptationIdeaCreate(AdaptationIdeaBase):
    workspace_id: int
    trend_item_id: int
    viral_analysis_id: int

class AdaptationIdeaResponse(AdaptationIdeaBase):
    id: int
    workspace_id: int
    trend_item_id: int
    viral_analysis_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class GenerateAdaptationsRequest(BaseModel):
    viral_analysis_id: int
    # Ручная настройка или сохраненный бренд
    use_manual_filters: bool = True
    brand_profile_id: Optional[int] = None
    
    # Фильтры
    niche: Optional[str] = None
    target_audiences: Optional[List[str]] = None
    tone_of_voice: Optional[str] = None
    video_type: Optional[str] = None
    geo: Optional[str] = None
    
    # В какую папку сохранить (live_video, ai_video, cartoon)
    folder: str = Field(..., description="live_video | ai_video | cartoon")

    @model_validator(mode='after')
    def check_brand_profile_or_filters(self):
        if not self.use_manual_filters and not self.brand_profile_id:
            raise ValueError('Если use_manual_filters=False, необходимо передать brand_profile_id')
        return self

# НОВАЯ СХЕМА ДЛЯ ЭНДПОИНТА /scripts/generate (Шаг 4)
class GenerateScriptRequest(BaseModel):
    adaptation_idea_id: int
    viral_analysis_id: int
    script_type: str = Field(..., description="live_video | ai | cartoon")
    count: int = 1
    target_duration: int = Field(30, description="Длительность видео в секундах (15, 30, 60, 90, 120)")