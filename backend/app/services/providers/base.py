"""
Базовый слой провайдеров платформ (YouTube / Instagram / Telegram / TikTok).

Идея: любой источник трендов подключается через единый интерфейс
PlatformProvider. Провайдер знает, КАК ходить в конкретную платформу,
и отдаёт наружу нейтральные DTO (ProfileData / ItemData / MetricsData),
не зависящие от наших ORM-моделей.

Реальная реализация провайдеров появится в Фазе 2.
Сейчас здесь только контракт (интерфейс) + DTO.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# DTO — нейтральные структуры данных, общие для всех платформ
# ---------------------------------------------------------------------------
class MetricsData(BaseModel):
    """Метрики одного ролика/поста. Все поля опциональны:
    у разных платформ доступен разный набор."""

    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None
    saves: Optional[int] = None

    # Сырой ответ платформы — на случай, если понадобится что-то ещё
    raw: Optional[Dict[str, Any]] = None


class ItemData(BaseModel):
    """Одна единица контента (Reel / Shorts / видео / пост)."""

    external_id: str = Field(..., description="ID ролика на платформе")
    url: str = Field(..., description="Ссылка на ролик")

    platform: str = Field(..., description="youtube / instagram / telegram / tiktok")

    title: Optional[str] = None
    description: Optional[str] = None
    caption: Optional[str] = None

    author_username: Optional[str] = None
    author_external_id: Optional[str] = None

    thumbnail_url: Optional[str] = None
    media_url: Optional[str] = None
    duration_seconds: Optional[float] = None

    published_at: Optional[datetime] = None

    metrics: MetricsData = Field(default_factory=MetricsData)

    # Сырой ответ платформы (для отладки / будущих полей)
    raw: Optional[Dict[str, Any]] = None


class ProfileData(BaseModel):
    """Профиль/канал/аккаунт источника."""

    external_id: str = Field(..., description="ID профиля на платформе")
    username: Optional[str] = None
    display_name: Optional[str] = None
    url: Optional[str] = None

    platform: str = Field(..., description="youtube / instagram / telegram / tiktok")

    followers_count: Optional[int] = None
    following_count: Optional[int] = None
    posts_count: Optional[int] = None

    avatar_url: Optional[str] = None
    bio: Optional[str] = None

    raw: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Абстрактный интерфейс провайдера
# ---------------------------------------------------------------------------
class PlatformProvider(ABC):
    """Единый контракт для всех платформенных провайдеров.

    Каждая платформа (YouTube, Instagram, Telegram, TikTok) реализует
    эти методы по-своему, но снаружи все они выглядят одинаково.
    """

    #: Человекочитаемое имя платформы (для логов): "youtube", "instagram" ...
    platform: str = "base"

    #: Типы источников (SOURCE_TYPES), которые обслуживает этот провайдер.
    #: Заполняется в наследниках. Используется фабрикой.
    supported_source_types: tuple[str, ...] = ()

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        # config — это Source.config (JSONB): токены, лимиты, доп. параметры.
        self.config: Dict[str, Any] = config or {}

    @abstractmethod
    async def fetch_profile(self, query: str) -> ProfileData:
        """Получить профиль/канал по username / channel_id / ссылке."""
        raise NotImplementedError

    @abstractmethod
    async def fetch_items(
        self,
        query: str,
        *,
        limit: int = 20,
    ) -> List[ItemData]:
        """Получить список последних роликов источника
        (по профилю / хэштегу / поисковому запросу)."""
        raise NotImplementedError

    @abstractmethod
    async def fetch_metrics(self, external_id: str) -> MetricsData:
        """Получить свежие метрики конкретного ролика по его external_id."""
        raise NotImplementedError

    async def healthcheck(self) -> bool:
        """Проверка доступности провайдера/валидности токенов.
        По умолчанию — заглушка True. Переопределяется при необходимости."""
        return True
