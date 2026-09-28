"""
Фабрика провайдеров: по source_type возвращает нужный провайдер.

Источник правды по типам — SOURCE_TYPES из schemas.source.
Фабрика строит карту автоматически из атрибута supported_source_types
у каждого провайдера, поэтому добавить платформу = добавить класс + строку ниже.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Type

from app.schemas.source import SOURCE_TYPES
from app.services.providers.base import PlatformProvider
from app.services.providers.stubs import (
    InstagramProvider,
    TikTokProvider,
    ManualProvider,
)
from app.services.providers.youtube import YouTubeProvider
from app.services.providers.telegram import TelegramProvider


# Все зарегистрированные провайдеры.
# В Фазе 2 сюда просто добавляются реальные классы.
_PROVIDERS: tuple[Type[PlatformProvider], ...] = (
    InstagramProvider,
    YouTubeProvider,
    TelegramProvider,
    TikTokProvider,
    ManualProvider,
)


def _build_map() -> Dict[str, Type[PlatformProvider]]:
    """source_type -> класс провайдера (строится из supported_source_types)."""
    mapping: Dict[str, Type[PlatformProvider]] = {}
    for provider_cls in _PROVIDERS:
        for st in provider_cls.supported_source_types:
            if st in mapping:
                raise RuntimeError(
                    f"Конфликт провайдеров: source_type '{st}' "
                    f"уже занят {mapping[st].__name__}"
                )
            mapping[st] = provider_cls
    return mapping


# Строим карту один раз при импорте.
_SOURCE_TYPE_TO_PROVIDER: Dict[str, Type[PlatformProvider]] = _build_map()


# Самопроверка: все ли SOURCE_TYPES покрыты провайдерами.
_uncovered = set(SOURCE_TYPES) - set(_SOURCE_TYPE_TO_PROVIDER.keys())
if _uncovered:
    # Не роняем импорт жёстко, но громко предупреждаем в лог.
    print(
        f"[providers] ⚠️ Нет провайдера для source_type: {sorted(_uncovered)}. "
        f"Добавь класс в stubs.py и зарегистрируй в factory._PROVIDERS."
    )


def get_provider(
    source_type: str,
    config: Optional[Dict[str, Any]] = None,
) -> PlatformProvider:
    """Вернуть инстанс провайдера по source_type.

    :param source_type: один из SOURCE_TYPES.
    :param config: Source.config (JSONB) — токены/настройки, прокидываются в провайдер.
    :raises ValueError: если source_type неизвестен или не поддержан.
    """
    provider_cls = _SOURCE_TYPE_TO_PROVIDER.get(source_type)
    if provider_cls is None:
        raise ValueError(
            f"Неизвестный или неподдержанный source_type: '{source_type}'. "
            f"Доступно: {', '.join(sorted(_SOURCE_TYPE_TO_PROVIDER.keys()))}"
        )
    return provider_cls(config=config)


def get_provider_for_source(source: Any) -> PlatformProvider:
    """Удобный хелпер: принимает ORM-объект Source и достаёт из него всё сам."""
    return get_provider(source.source_type, config=getattr(source, "config", None))
