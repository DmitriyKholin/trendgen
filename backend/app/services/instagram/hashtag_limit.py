"""
Учёт лимита Instagram Hashtag Search.

Meta: не более 30 УНИКАЛЬНЫХ хэштегов за скользящее окно 7 дней
на один IG business user (ig_user_id). Повтор того же тега квоту не тратит.

Реализация на нашем trendgen_redis (REDIS_URL, db 0):
  ключ  ig:hashtag:{ig_user_id}:{tag}  = "1"  TTL = 7 дней (от первого запроса)
  used     = кол-во таких ключей (SCAN по паттерну)
  remaining = max(0, 30 - used)
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional

from redis.asyncio import Redis

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6387/0")

HASHTAG_LIMIT = int(os.getenv("IG_HASHTAG_LIMIT", "30"))
WINDOW_DAYS = int(os.getenv("IG_HASHTAG_WINDOW_DAYS", "7"))
WINDOW_SECONDS = WINDOW_DAYS * 24 * 3600

_KEY_PREFIX = "ig:hashtag"

# единый клиент на процесс (наш redis, не хостовый 6379)
_redis: Optional[Redis] = None


def _client() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(REDIS_URL, decode_responses=True)
    return _redis


def _norm(tag: str) -> str:
    return (tag or "").strip().lstrip("#").lower()


def _key(ig_user_id: str, tag: str) -> str:
    return f"{_KEY_PREFIX}:{ig_user_id}:{_norm(tag)}"


def _pattern(ig_user_id: str) -> str:
    return f"{_KEY_PREFIX}:{ig_user_id}:*"


@dataclass
class HashtagLimitStatus:
    limit: int
    used: int
    remaining: int
    window_days: int
    reset_at: Optional[int] = None  # unix-ts, когда освободится ближайший слот

    def as_dict(self) -> dict:
        return {
            "limit": self.limit,
            "used": self.used,
            "remaining": self.remaining,
            "window_days": self.window_days,
            "reset_at": self.reset_at,
        }


async def _scan_keys(ig_user_id: str) -> list[str]:
    r = _client()
    keys: list[str] = []
    cursor = 0
    pattern = _pattern(ig_user_id)
    while True:
        cursor, batch = await r.scan(cursor=cursor, match=pattern, count=200)
        keys.extend(batch)
        if cursor == 0:
            break
    return keys


async def get_status(ig_user_id: str) -> HashtagLimitStatus:
    """Текущее состояние лимита (used/remaining) + когда освободится слот."""
    r = _client()
    keys = await _scan_keys(ig_user_id)
    used = len(keys)

    reset_at: Optional[int] = None
    if used >= HASHTAG_LIMIT and keys:
        # ближайший освобождающийся слот = минимальный оставшийся TTL
        min_ttl = None
        for k in keys:
            ttl = await r.ttl(k)
            if ttl is None or ttl < 0:
                continue
            if min_ttl is None or ttl < min_ttl:
                min_ttl = ttl
        if min_ttl is not None:
            reset_at = int(time.time()) + int(min_ttl)

    return HashtagLimitStatus(
        limit=HASHTAG_LIMIT,
        used=used,
        remaining=max(0, HASHTAG_LIMIT - used),
        window_days=WINDOW_DAYS,
        reset_at=reset_at,
    )


async def is_known_tag(ig_user_id: str, tag: str) -> bool:
    """Тег уже в текущем окне (повтор — квоту не тратит)."""
    r = _client()
    return bool(await r.exists(_key(ig_user_id, tag)))


async def check_allowed(ig_user_id: str, tag: str) -> tuple[bool, HashtagLimitStatus]:
    """
    Можно ли выполнить поиск по тегу?
    - если тег уже известен в окне -> True (квота не тратится)
    - иначе True только если remaining > 0
    Тег здесь НЕ регистрируется (регистрируем после успешного ответа Graph).
    """
    status = await get_status(ig_user_id)
    if await is_known_tag(ig_user_id, tag):
        return True, status
    return (status.remaining > 0), status


async def register_tag(ig_user_id: str, tag: str) -> HashtagLimitStatus:
    """
    Зарегистрировать успешно запрошенный тег (TTL 7 дней от первого запроса).
    NX — не сбрасываем TTL для уже существующего тега.
    """
    r = _client()
    await r.set(_key(ig_user_id, tag), "1", ex=WINDOW_SECONDS, nx=True)
    return await get_status(ig_user_id)
