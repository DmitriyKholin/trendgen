"""
Заглушки/ручные провайдеры платформ, для которых пока нет
автоматического сбора метрик.

TelegramProvider и YouTubeProvider вынесены в отдельные модули
(telegram.py / youtube.py) — здесь их нет.

Instagram сейчас работает в РУЧНОМ режиме: на бесплатном плане
метрики недоступны (RapidAPI используется только для скачивания видео).
Поэтому авто-синк Instagram НЕ падает в ошибку, а мягко возвращает
пустой список — источник остаётся активным, ролики добавляются вручную.
"""

from __future__ import annotations

from typing import List

from app.services.providers.base import (
    PlatformProvider,
    ProfileData,
    ItemData,
    MetricsData,
)


class _NotImplementedProvider(PlatformProvider):
    """Общий базовый стаб: все методы кидают понятную ошибку."""

    def _fail(self) -> None:
        raise NotImplementedError(
            f"Провайдер '{self.platform}' ещё не реализован (Фаза 2)."
        )

    async def fetch_profile(self, query: str) -> ProfileData:
        self._fail()

    async def fetch_items(self, query: str, *, limit: int = 20) -> List[ItemData]:
        self._fail()

    async def fetch_metrics(self, external_id: str) -> MetricsData:
        self._fail()

    async def healthcheck(self) -> bool:
        return False


class _ManualBaseProvider(PlatformProvider):
    """
    Базовый «ручной» провайдер: автоматический сбор недоступен, но источник
    считается рабочим. Авто-синк НЕ падает — просто возвращает пустой список.
    Профиль/метрики точечно недоступны и сообщают об этом внятно.
    """

    #: Текст-подсказка для UI (кладётся в source.last_error синком — см. source_sync).
    manual_notice: str = "Источник в ручном режиме: автосбор недоступен."

    async def fetch_profile(self, query: str) -> ProfileData:
        raise NotImplementedError(self.manual_notice)

    async def fetch_items(self, query: str, *, limit: int = 20) -> List[ItemData]:
        # Ключевой момент: НЕ кидаем ошибку. Пустой список = синк проходит зелёным.
        return []

    async def fetch_metrics(self, external_id: str) -> MetricsData:
        raise NotImplementedError(self.manual_notice)

    async def healthcheck(self) -> bool:
        # Провайдер «здоров» как ручной инструмент, хоть и без автосбора.
        return True


class InstagramProvider(_ManualBaseProvider):
    platform = "instagram"
    supported_source_types = ("instagram_profile", "instagram_hashtag")
    manual_notice = (
        "Instagram в ручном режиме: на текущем плане метрики недоступны. "
        "Добавляйте ролики вручную через «Ролики»."
    )


class TikTokProvider(_NotImplementedProvider):
    platform = "tiktok"
    supported_source_types = ("tiktok_profile",)


class ManualProvider(_ManualBaseProvider):
    """Ручная коллекция: наполняется человеком. Автосбор не имеет смысла."""

    platform = "manual"
    supported_source_types = ("manual_collection",)
    manual_notice = "Ручная коллекция: добавляйте ролики вручную."
