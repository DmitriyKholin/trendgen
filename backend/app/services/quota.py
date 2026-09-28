"""Учёт расхода квоты YouTube Data API (общий ключ на всё приложение).

Квота Google = 10 000 units/день на ПРОЕКТ, сброс в полночь Pacific Time.
Считаем два уровня: глобальный (защита проекта) и на workspace (честная доля).
Хранилище — Redis (INCRBY + EXPIRE, авто-сброс).
"""
from __future__ import annotations

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from redis.asyncio import Redis

# Google сбрасывает квоту в полночь Pacific Time, НЕ по UTC/МСК!
PACIFIC = ZoneInfo("America/Los_Angeles")

GLOBAL_SOFT_LIMIT = int(os.getenv("YT_QUOTA_GLOBAL", "9000"))      # запас 1000 от 10000
PER_WORKSPACE_LIMIT = int(os.getenv("YT_QUOTA_PER_WS", "1500"))    # доля на воркспейс

# стоимость sync по типу источника (units)
COST_BY_TYPE = {
    "youtube_search": 101,   # search.list(100) + videos.list(1)
    "youtube_channel": 2,    # RSS бесплатно + videos.list(1), +1 запас
}
DEFAULT_COST = 2

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6387/0")
_redis: Redis | None = None


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(REDIS_URL, decode_responses=True)
    return _redis


class QuotaError(Exception):
    """Дневной лимит исчерпан (глобальный или на workspace)."""


def _day() -> str:
    return datetime.now(PACIFIC).strftime("%Y-%m-%d")   # день по Pacific Time


def estimate_cost(source_type: str) -> int:
    return COST_BY_TYPE.get(source_type, DEFAULT_COST)


async def check(workspace_id: int, source_type: str) -> None:
    """Проверка ПЕРЕД запросом. Кидает QuotaError, если лимит будет превышен."""
    r = get_redis()
    day = _day()
    est = estimate_cost(source_type)

    g = int(await r.get(f"yt_quota:global:{day}") or 0)
    if g + est > GLOBAL_SOFT_LIMIT:
        raise QuotaError(
            "Дневная квота сервиса YouTube почти исчерпана. "
            "Попробуйте позже (сброс в ~11:00 МСК)."
        )

    w = int(await r.get(f"yt_quota:ws:{workspace_id}:{day}") or 0)
    if w + est > PER_WORKSPACE_LIMIT:
        raise QuotaError(
            "Ваш дневной лимит синхронизаций YouTube исчерпан. "
            "Попробуйте завтра."
        )


async def commit(workspace_id: int, source_type: str) -> None:
    """Списание ПОСЛЕ успешного sync."""
    r = get_redis()
    day = _day()
    spent = estimate_cost(source_type)
    ttl = 60 * 60 * 36   # 36ч — точно переживёт сброс PT

    for key in (f"yt_quota:global:{day}", f"yt_quota:ws:{workspace_id}:{day}"):
        await r.incrby(key, spent)
        await r.expire(key, ttl)


async def usage(workspace_id: int) -> dict:
    """Для отображения в UI / логах."""
    r = get_redis()
    day = _day()
    return {
        "global_used": int(await r.get(f"yt_quota:global:{day}") or 0),
        "global_limit": GLOBAL_SOFT_LIMIT,
        "workspace_used": int(await r.get(f"yt_quota:ws:{workspace_id}:{day}") or 0),
        "workspace_limit": PER_WORKSPACE_LIMIT,
    }