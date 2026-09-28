"""
Базовый слой ПУБЛИКАЦИИ контента (автопостинг).

Отдельно от providers/ — там ЧТЕНИЕ трендов, здесь ЗАПИСЬ (постинг)
в наши подключённые аккаунты. Контракт единый: PublishTarget.

Каждая платформа (Telegram / YouTube / Instagram / TikTok) реализует
publish() по-своему, но снаружи выглядит одинаково.

DTO нейтральны и не зависят от ORM.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Тип медиа
# ---------------------------------------------------------------------------
class MediaKind(str, Enum):
    VIDEO = "video"
    PHOTO = "photo"
    TEXT = "text"  # только текст (актуально для Telegram)


# ---------------------------------------------------------------------------
# Запрос на публикацию (нейтральный DTO)
# ---------------------------------------------------------------------------
class PublishRequest(BaseModel):
    """Всё, что нужно, чтобы опубликовать один пост на любой платформе."""

    kind: MediaKind = MediaKind.VIDEO

    # Локальный путь к файлу на нашем сервере (uploads/...).
    # Для Telegram/YouTube — грузим файл напрямую.
    media_path: Optional[str] = None

    # Публичный HTTPS URL медиа.
    # Для Instagram ОБЯЗАТЕЛЕН (IG сам скачивает файл по URL).
    media_url: Optional[str] = None

    title: Optional[str] = None
    caption: Optional[str] = None
    hashtags: List[str] = Field(default_factory=list)

    # Доп. параметры под конкретную платформу (privacy_status, ig_share_to_feed и т.д.)
    extra: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Результат публикации
# ---------------------------------------------------------------------------
class PublishResult(BaseModel):
    """Итог одной публикации."""

    success: bool
    platform: str

    # ID поста/видео на платформе (если удалось)
    external_id: Optional[str] = None
    # Ссылка на опубликованный пост
    external_url: Optional[str] = None

    # Человекочитаемое сообщение (успех/причина ошибки) — покажем в UI
    message: Optional[str] = None

    # Требует ручного шага/одобрения (напр. TikTok App Review, YouTube verification)
    needs_review: bool = False

    raw: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Абстрактный контракт "куда публикуем"
# ---------------------------------------------------------------------------
class PublishTarget(ABC):
    """Единый контракт для всех паблишеров.

    :param account: ORM-объект подключённого аккаунта
                    (YouTubeAccount / InstagramAccount / ...).
                    Для Telegram — Source или конфиг канала.
    :param db: AsyncSession — нужен паблишерам, которые обновляют токены (YouTube).
    """

    #: Имя платформы: "telegram" / "youtube" / "instagram" / "tiktok"
    platform: str = "base"

    #: Какие типы медиа поддерживает платформа
    supported_kinds: tuple[MediaKind, ...] = ()

    #: Требуется ли публичный HTTPS URL медиа (True для Instagram)
    requires_public_url: bool = False

    def __init__(self, account: Any = None, db: Any = None) -> None:
        self.account = account
        self.db = db

    @abstractmethod
    async def publish(self, request: PublishRequest) -> PublishResult:
        """Опубликовать пост. Не должен кидать — при ошибке возвращает
        PublishResult(success=False, message=...)."""
        raise NotImplementedError

    async def healthcheck(self) -> bool:
        """Готов ли таргет к постингу (валиден токен / доступ)."""
        return True

    # ---- утилиты ----
    def _compose_caption(self, request: PublishRequest) -> str:
        """Собирает финальный текст: caption + хэштеги."""
        parts: List[str] = []
        if request.caption:
            parts.append(request.caption.strip())
        if request.hashtags:
            tags = " ".join(
                f"#{t.lstrip('#')}" for t in request.hashtags if t.strip()
            )
            if tags:
                parts.append(tags)
        return "\n\n".join(parts).strip()
