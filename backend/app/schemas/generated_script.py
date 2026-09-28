from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class ShotItem(BaseModel):
    shot: Optional[int] = None
    shot_size: Optional[str] = None # Плановость (Крупный, средний и т.д.)
    description: str
    duration: Optional[float] = None
    camera_movement: Optional[str] = None
    optics_equipment: Optional[str] = None
    lighting: Optional[str] = None
    sound_design: Optional[str] = None # Саунд-дизайн и Озвучка (SFX)
    on_screen_text: Optional[str] = None


class GeneratedScriptBase(BaseModel):
    title: str
    script_type: str = "live"
    folder: str = "live_video" # НОВОЕ ПОЛЕ
    hook: Optional[str] = None
    script_text: str
    cta: Optional[str] = None
    caption: Optional[str] = None
    hashtags: Optional[List[str]] = None
    shot_list: Optional[List[Dict[str, Any]]] = None
    estimated_duration: Optional[float] = None
    status: str = "draft"


class GeneratedScriptCreate(GeneratedScriptBase):
    workspace_id: int
    trend_item_id: Optional[int] = None
    viral_analysis_id: Optional[int] = None
    adaptation_idea_id: Optional[int] = None # НОВОЕ ПОЛЕ


class GeneratedScriptUpdate(BaseModel):
    title: Optional[str] = None
    script_type: Optional[str] = None
    folder: Optional[str] = None
    hook: Optional[str] = None
    script_text: Optional[str] = None
    cta: Optional[str] = None
    caption: Optional[str] = None
    hashtags: Optional[List[str]] = None
    shot_list: Optional[List[Dict[str, Any]]] = None
    estimated_duration: Optional[float] = None
    status: Optional[str] = None


class GeneratedScriptResponse(GeneratedScriptBase):
    id: int
    workspace_id: int
    trend_item_id: int
    viral_analysis_id: Optional[int] = None
    adaptation_idea_id: Optional[int] = None
    instagram_media_id: Optional[int] = None
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class GenerateScriptsRequest(BaseModel):
    adaptation_idea_id: Optional[int] = None
    adaptation_id: Optional[int] = None # Поле для совместимости с фронтендом
    script_type: Optional[str] = "live"
    video_type: Optional[str] = None # Поле для совместимости с фронтендом
    brand_profile_id: Optional[int] = None
    viral_analysis_id: Optional[int] = None
    count: int = Field(default=1, ge=1, le=10) # Генерируем 1 сценарий на 1 идею по дефолту
    platform: Optional[str] = None          
    target_duration: Optional[float] = None 
    duration_seconds: Optional[float] = None # Поле для совместимости с фронтендом
    goal: Optional[str] = None              
    language: Optional[str] = None          
    extra_instructions: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def map_frontend_fields(cls, values: Any) -> Any:
        if isinstance(values, dict):
            # 1. Маппинг ID адаптации
            if "adaptation_id" in values and not values.get("adaptation_idea_id"):
                values["adaptation_idea_id"] = values["adaptation_id"]
            
            # 2. Маппинг длительности
            if "duration_seconds" in values and not values.get("target_duration"):
                try:
                    values["target_duration"] = float(values["duration_seconds"])
                except (ValueError, TypeError):
                    pass

            # 3. Маппинг типа видео (русский текст с фронта -> системный ключ)
            if "video_type" in values and not values.get("script_type"):
                vt = values["video_type"]
                if vt == "Нейровидео":
                    values["script_type"] = "ai"
                elif vt == "Анимация (2D/3D)":
                    values["script_type"] = "cartoon"
                else:
                    values["script_type"] = "live"
        return values


class GenerateScriptsResponse(BaseModel):
    trend_item_id: int
    count: int
    scripts: List[GeneratedScriptResponse]
    message: str


class PublishScriptRequest(BaseModel):
    instagram_media_id: Optional[int] = None
    ig_media_id: Optional[str] = None
    instagram_account_id: Optional[int] = None

    @model_validator(mode="after")
    def _require_media_ref(self):
        if self.instagram_media_id is not None:
            return self
        if self.ig_media_id and self.instagram_account_id:
            return self
        raise ValueError(
            "Укажи instagram_media_id ИЛИ (ig_media_id + instagram_account_id)"
        )


class ScriptMediaMetrics(BaseModel):
    plays: Optional[int] = None
    reach: Optional[int] = None
    like_count: Optional[int] = None
    comments_count: Optional[int] = None
    saves: Optional[int] = None
    shares: Optional[int] = None
    total_interactions: Optional[int] = None
    avg_watch_time: Optional[float] = None
    engagement_rate: Optional[float] = None 


class ScriptVsBenchmark(BaseModel):
    plays_ratio: Optional[float] = None
    engagement_ratio: Optional[float] = None
    saves_ratio: Optional[float] = None
    comments_ratio: Optional[float] = None
    is_above_average: Optional[bool] = None


class ScriptPerformanceResponse(BaseModel):
    script: GeneratedScriptResponse
    media: Optional[Any] = None  
    metrics: Optional[ScriptMediaMetrics] = None
    vs_benchmark: Optional[ScriptVsBenchmark] = None
    message: str = "ok"