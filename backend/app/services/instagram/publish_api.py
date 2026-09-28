"""
Ф3.2: Instagram Reels publish API (Graph API v21.0).

Флоу публикации Reel (3 шага, как требует Meta):
  1) create_reel_container  → POST {ig_user_id}/media {media_type:REELS, video_url, caption}
                              → creation_id
  2) wait_container_ready   → GET {creation_id}?fields=status_code  (polling до FINISHED)
                              IG сам скачивает video_url и транскодит — это НЕ мгновенно.
  3) publish_container       → POST {ig_user_id}/media_publish {creation_id}
                              → media_id, затем GET permalink

Все Graph-вызовы идут через graph_get / graph_post из media.py (единый error-handling,
GraphAPIError, токен не светится в логах).

video_url ОБЯЗАН быть публичным HTTPS (наш get_public_url → https://trendgen.pro/media/renders/...).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from app.services.instagram.media import graph_get, graph_post, GraphAPIError

logger = logging.getLogger(__name__)


async def create_reel_container(
    ig_user_id: str,
    access_token: str,
    video_url: str,
    caption: str = "",
    *,
    share_to_feed: bool = True,
) -> str:
    """Шаг 1: создать media-контейнер для Reel. Возвращает creation_id."""
    data: dict[str, Any] = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption or "",
        "share_to_feed": "true" if share_to_feed else "false",
    }
    resp = await graph_post(f"{ig_user_id}/media", access_token, data)
    creation_id = resp.get("id")
    if not creation_id:
        raise GraphAPIError(
            f"IG: контейнер создан, но нет id в ответе: {resp}",
            body=resp,
        )
    logger.info("IG Reel container created: %s", creation_id)
    return str(creation_id)


async def wait_container_ready(
    creation_id: str,
    access_token: str,
    *,
    max_wait: float = 180.0,
    interval: float = 5.0,
) -> None:
    """Шаг 2: polling статуса контейнера до FINISHED.

    IG скачивает video_url и обрабатывает видео — занимает от секунд до минут.
    status_code: IN_PROGRESS | FINISHED | ERROR | EXPIRED | PUBLISHED
    Кидает GraphAPIError при ERROR/EXPIRED/таймауте.
    """
    waited = 0.0
    last_status = "?"
    while waited < max_wait:
        resp = await graph_get(
            creation_id,
            access_token,
            {"fields": "status_code,status"},
        )
        last_status = resp.get("status_code") or "?"
        if last_status == "FINISHED":
            logger.info("IG container %s ready (FINISHED) after %.0fs", creation_id, waited)
            return
        if last_status in ("ERROR", "EXPIRED"):
            raise GraphAPIError(
                f"IG: обработка контейнера завершилась статусом {last_status}. "
                f"detail={resp.get('status')}",
                body=resp,
            )
        # IN_PROGRESS — ждём
        await asyncio.sleep(interval)
        waited += interval

    raise GraphAPIError(
        f"IG: контейнер {creation_id} не готов за {max_wait:.0f}s "
        f"(последний статус: {last_status}). Видео слишком большое/долго качается?"
    )


async def publish_container(
    ig_user_id: str,
    access_token: str,
    creation_id: str,
) -> dict[str, Any]:
    """Шаг 3: опубликовать контейнер. Возвращает {id, permalink}."""
    resp = await graph_post(
        f"{ig_user_id}/media_publish",
        access_token,
        {"creation_id": creation_id},
    )
    media_id = resp.get("id")
    if not media_id:
        raise GraphAPIError(
            f"IG: publish выполнен, но нет media id: {resp}",
            body=resp,
        )
    media_id = str(media_id)
    logger.info("IG Reel published: media_id=%s", media_id)

    # получить permalink (не критично — если упадёт, вернём без него)
    permalink: Optional[str] = None
    try:
        pl = await graph_get(media_id, access_token, {"fields": "permalink"})
        permalink = pl.get("permalink")
    except Exception as e:
        logger.warning("IG: не удалось получить permalink для %s: %s", media_id, e)

    return {"id": media_id, "permalink": permalink}


async def publish_reel(
    ig_user_id: str,
    access_token: str,
    video_url: str,
    caption: str = "",
    *,
    share_to_feed: bool = True,
    max_wait: float = 180.0,
    interval: float = 5.0,
) -> dict[str, Any]:
    """Полный флоу Reel одним вызовом: create → wait → publish.

    Возвращает {id, permalink}. Кидает GraphAPIError при ошибке
    (Publisher оборачивает в PublishResult(success=False)).
    """
    creation_id = await create_reel_container(
        ig_user_id, access_token, video_url, caption, share_to_feed=share_to_feed
    )
    await wait_container_ready(
        creation_id, access_token, max_wait=max_wait, interval=interval
    )
    return await publish_container(ig_user_id, access_token, creation_id)
