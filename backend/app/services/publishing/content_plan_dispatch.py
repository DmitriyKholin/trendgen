"""
Ф10.1-b / Фаза 4: диспетчер автопостинга из контент-плана (мультиплатформа).

Логика (без побочки в БД публикации):
  scheduled + scheduled_at<=now  →  создать PublishJob(queued)  →  вернуть job_id.
Сам постинг делает существующий publish_job_task (переиспользуем, не дублируем).

Фаза 4:
  • Валидация таргета обобщена: targets.validate_target(db, platform, target_id, ws)
    — резолвит Telegram/YouTube/Instagram единообразно (без TG-хардкода).
  • Обязательность медиа определяется targets.requires_media(platform):
    IG/YT без media_asset_id — нельзя; Telegram-текст — можно.
  • publish_extra пункта (privacy/tags/hashtags/…) пробрасывается в PublishJob.extra.

Стиль: scheduler_service.py (чистые async-функции над сессией).
"""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import crud_content_plan_item, crud_publish_job
from app.models.content_plan_item import ContentPlanItem
from app.services.publishing import targets as publish_targets

logger = logging.getLogger(__name__)


class DispatchSkip(Exception):
    """Пункт нельзя опубликовать сейчас (валидация канала/данных)."""


async def _validate_target(
    db: AsyncSession,
    item: ContentPlanItem,
) -> None:
    """Проверить, что канал публикации годен (мультиплатформа, Фаза 4).

    Единая точка правды — services.publishing.targets:
      • validate_target() резолвит TG/YT/IG (найден, активен, тот же workspace);
      • requires_media() решает, обязателен ли media_asset_id.
    """
    platform = (item.platform or "").strip().lower()
    if not platform:
        raise DispatchSkip("У пункта не указана платформа (platform пуст)")
    if not item.publish_target_id:
        raise DispatchSkip("Не указан канал публикации (publish_target_id)")

    # 4.2: медиа обязательно для платформ, которые не умеют текстом (IG/YT).
    if publish_targets.requires_media(platform) and not item.media_asset_id:
        raise DispatchSkip(
            f"Для '{platform}' обязателен медиафайл (media_asset_id), "
            f"публикация без видео невозможна"
        )

    # 4.1: обобщённая валидация таргета (найден / активен / этот воркспейс).
    try:
        await publish_targets.validate_target(
            db,
            platform=platform,
            target_id=item.publish_target_id,
            workspace_id=item.workspace_id,
        )
    except publish_targets.TargetError as e:
        # приводим к понятному DispatchSkip (диспетчер пометит пункт publish_failed)
        raise DispatchSkip(str(e))


async def build_publish_job_for_item(
    db: AsyncSession,
    item: ContentPlanItem,
) -> int:
    """
    Создать PublishJob(queued) для пункта контент-плана и перевести
    пункт в publishing (защита от повторной постановки).
    Возвращает job_id для последующего .kiq().
    При невалидном канале — помечает пункт publish_failed и пробрасывает DispatchSkip.
    """
    try:
        await _validate_target(db, item)
    except DispatchSkip as e:
        await crud_content_plan_item.mark_publish_failed(db, item, error=str(e))
        raise

    platform = (item.platform or "").strip().lower()

    job = await crud_publish_job.create_publish_job(
        db,
        workspace_id=item.workspace_id,
        created_by_user_id=item.responsible_user_id,
        platform=platform,
        target_ref=str(item.publish_target_id),
        generated_script_id=item.generated_script_id,
        media_asset_id=item.media_asset_id,
        kind="video",
        title=item.title,
        caption=item.notes,
        status="queued",
        # Фаза 4: настройки постинга (privacy/tags/hashtags/…) идут в job.extra как есть
        extra=item.publish_extra or None,
    )
    # связываем job с пунктом (nullable FK был добавлен в publish_jobs)
    job.content_plan_item_id = item.id
    db.add(job)
    await db.commit()
    await db.refresh(job)

    # переводим пункт в publishing ДО .kiq — защита от дублей на след. тике
    await crud_content_plan_item.mark_publishing(db, item, publish_job_id=job.id)

    return job.id
