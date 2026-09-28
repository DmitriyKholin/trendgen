"""
Фабрика паблишеров: platform -> экземпляр PublishTarget.

Принцип: паблишеру ПЕРЕДАЮТ готовый account-объект (не он лезет в БД).
Это делает всё мультитенантным из коробки.

Сейчас поддержан telegram. Задел под youtube/instagram/tiktok.
"""
from __future__ import annotations

from typing import Any

from app.services.publishing.base import PublishTarget
from app.services.publishing.telegram import TelegramPublisher
from app.services.publishing.youtube import YouTubePublisher
from app.services.publishing.instagram import InstagramPublisher


def get_publisher(platform: str, account: Any, db: Any = None) -> PublishTarget:
    """Вернуть паблишер под платформу.

    :param platform: "telegram" | "youtube" | "instagram" | "tiktok"
    :param account:  готовый account-объект (для telegram — _Acc с .bot_token + .channel_ref)
    :param db:       AsyncSession (нужен паблишерам, обновляющим токены)
    """
    p = (platform or "").strip().lower()

    if p == "telegram":
        return TelegramPublisher(account=account, db=db)

    if p == "youtube":
        return YouTubePublisher(account=account, db=db)

    if p == "instagram":
        return InstagramPublisher(account=account, db=db)

    if p == "tiktok":
        raise NotImplementedError(
            f"Публикация в «{p}» пока не подключена. "
            f"Доступны: Telegram, YouTube, Instagram."
        )

    raise ValueError(f"Неизвестная платформа публикации: «{platform}».")
