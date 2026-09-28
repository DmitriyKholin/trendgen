"""
Pydantic-схемы для TelegramTarget (Ф10.1 — автопостинг Bot API).

ВАЖНО: bot_token наружу НИКОГДА не отдаётся (нет в *Out-схемах).
На вход принимаем plain-токен, шифруем в CRUD.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ---------- INPUT ----------
class TelegramTargetCreate(BaseModel):
    workspace_id: int = Field(..., description="ID воркспейса")
    title: str = Field(..., min_length=1, max_length=255,
                       description="Человекочитаемое имя канала")
    bot_token: str = Field(..., min_length=20, max_length=512,
                           description="Токен бота от @BotFather (plain, шифруется на сервере)")
    channel_ref: str = Field(..., min_length=2, max_length=255,
                             description="@username канала ИЛИ числовой -100xxxxxxxxxx")

    @field_validator("title", "bot_token", "channel_ref")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("channel_ref")
    @classmethod
    def _check_channel_ref(cls, v: str) -> str:
        v = v.strip()
        if not (v.startswith("@") or v.lstrip("-").isdigit()):
            raise ValueError("channel_ref должен быть @username или числовой ID (-100…)")
        return v


class TelegramTargetUpdate(BaseModel):
    """Частичное обновление. bot_token опционален — задать только при ротации."""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    channel_ref: Optional[str] = Field(None, min_length=2, max_length=255)
    bot_token: Optional[str] = Field(None, min_length=20, max_length=512)
    is_active: Optional[bool] = None

    @field_validator("channel_ref")
    @classmethod
    def _check_channel_ref(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not (v.startswith("@") or v.lstrip("-").isdigit()):
            raise ValueError("channel_ref должен быть @username или числовой ID (-100…)")
        return v


# ---------- OUTPUT (без токена!) ----------
class TelegramTargetOut(BaseModel):
    id: int
    workspace_id: int
    created_by_user_id: Optional[int] = None
    title: str
    channel_ref: str
    bot_username: Optional[str] = None
    channel_title: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------- validation result (для эндпоинта проверки токена) ----------
class TelegramTargetValidateResult(BaseModel):
    ok: bool
    bot_username: Optional[str] = None
    channel_title: Optional[str] = None
    error: Optional[str] = None
