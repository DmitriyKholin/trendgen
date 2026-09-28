"""Глобальный дневной потолок дорогих AI-операций на весь проект TrendGen.

Отдельно от quota.py (тот считает units YouTube Data API).
Здесь считаем РЕАЛЬНЫЕ ДЕНЬГИ: скачивания видео (RapidAPI), Vision-анализ,
LLM-генерации (OpenRouter). Это последний предохранитель бюджета поверх
пользовательских лимитов воркспейса (auto_pipeline_max_videos).

Хранилище — тот же Redis, что и в quota.py (переиспользуем get_redis()).
Ключи: ai_quota:{YYYY-MM-DD}:{kind} — свой префикс, не пересекается с yt_quota:*.
Сброс — по UTC-суткам (TTL 36ч точно переживёт полночь).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

# переиспользуем готовый Redis-клиент (один на процесс)
from app.services.quota import get_redis

# Дневные потолки на ВЕСЬ проект (все воркспейсы вместе).
# Настраиваются через env, есть безопасные дефолты.
AI_DAILY_LIMITS = {
    "rapidapi": int(os.getenv("AI_QUOTA_RAPIDAPI", "100")),  # скачиваний видео/день
    "vision":   int(os.getenv("AI_QUOTA_VISION",   "100")),  # Vision-анализов/день
    "llm":      int(os.getenv("AI_QUOTA_LLM",      "500")),  # LLM-генераций/день
    # YouTube upload = 1600 quota units; дневной лимит Google 10000 → ~6 видео/день.
    # Считаем ШТУКИ заливок (не units). Настраивается через env.
    "youtube_upload": int(os.getenv("AI_QUOTA_YT_UPLOAD", "6")),
}

_TTL = 60 * 60 * 36  # 36ч — переживёт сброс суток


class AIQuotaError(Exception):
    """Глобальный дневной лимит AI-операций проекта исчерпан."""


def _day() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _key(kind: str) -> str:
    return f"ai_quota:{_day()}:{kind}"


def _limit(kind: str) -> int:
    if kind not in AI_DAILY_LIMITS:
        raise ValueError(f"Unknown AI quota kind: {kind!r}")
    return AI_DAILY_LIMITS[kind]


async def ai_can_spend(kind: str, n: int = 1) -> bool:
    """Проверка БЕЗ списания: влезет ли ещё n операций типа kind сегодня."""
    r = get_redis()
    used = int(await r.get(_key(kind)) or 0)
    return used + n <= _limit(kind)


async def ai_spend(kind: str, n: int = 1) -> bool:
    """Атомарное списание n операций. Возвращает True, если уложились в лимит.

    Если после инкремента лимит превышен — откатываем (decrby) и возвращаем False.
    Так исключаем гонку между двумя воркерами.
    """
    r = get_redis()
    key = _key(kind)
    new_val = await r.incrby(key, n)
    await r.expire(key, _TTL)
    if new_val > _limit(kind):
        await r.decrby(key, n)  # откат, лимит исчерпан
        return False
    return True


async def ai_usage() -> dict:
    """Текущий расход по всем типам (для логов / админ-эндпоинта)."""
    r = get_redis()
    out: dict[str, dict[str, int]] = {}
    for kind, lim in AI_DAILY_LIMITS.items():
        used = int(await r.get(_key(kind)) or 0)
        out[kind] = {"used": used, "limit": lim, "left": max(0, lim - used)}
    return out
