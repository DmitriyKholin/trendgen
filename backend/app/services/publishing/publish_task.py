"""
Воркер-таск публикации: PublishJob -> постинг в подключённый таргет.

Ф1 (рефакторинг): Telegram-хардкод убран. Таргет резолвится через
services.publishing.targets.resolve_publish_account — воркер стал
мультиплатформенным. Telegram-поведение НЕ изменилось.

Регистрация: register_publish_task(broker) в app/core/worker.py.
Стиль: render_task.py (register_* + @broker.task + async_session_maker).

ШАГ A (Ф10.1): после финального статуса job — синхронизируем связанный
ContentPlanItem (mark_published / mark_publish_failed). Срабатывает ТОЛЬКО
если job.content_plan_item_id задан (ручной постинг из UI видео не трогаем).
"""
from __future__ import annotations

import os
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.db.database import async_session_maker
from app.models.publish_job import PublishJob
from app.models.media_asset import MediaAsset
from app.models.content_plan_item import ContentPlanItem
from app.crud import crud_content_plan_item as _cpi_crud
from app.services.storage import storage_service
from app.services.publishing.factory import get_publisher
from app.services.publishing.base import PublishRequest, MediaKind
from app.services.publishing.targets import (
    resolve_publish_account,
    TargetError,
)

logger = logging.getLogger(__name__)


async def _sync_content_plan_item(
    content_plan_item_id: int | None,
    *,
    success: bool,
    published_url: str | None = None,
    error: str | None = None,
) -> None:
    """
    Замыкаем цепочку job -> content_plan_item.

    Вызывается ПОСЛЕ того, как статус самого job уже закоммичен.
    fail-soft: любая ошибка здесь логируется, но не роняет таск (статус job
    уже сохранён корректно). Открывает СВОЮ сессию.
    """
    if not content_plan_item_id:
        return  # ручной постинг (job без пункта контент-плана) — ничего не делаем
    try:
        async with async_session_maker() as db:
            res = await db.execute(
                select(ContentPlanItem).where(
                    ContentPlanItem.id == content_plan_item_id))
            item = res.scalar_one_or_none()
            if not item:
                print(f"⚠️ [PUBLISH] content_plan_item {content_plan_item_id} не найден — синк пропущен")
                return
            if success:
                await _cpi_crud.mark_published(db, item, published_url=published_url)
                print(f"✅ [PUBLISH] content_plan_item {content_plan_item_id} → published")
            else:
                await _cpi_crud.mark_publish_failed(db, item, error=(error or "publish failed"))
                print(f"⚠️ [PUBLISH] content_plan_item {content_plan_item_id} → publish_failed")
    except Exception as sync_err:
        logger.exception(
            "sync content_plan_item %s failed", content_plan_item_id)
        print(f"⚠️ [PUBLISH] синк content_plan_item {content_plan_item_id} упал: {sync_err}")


def register_publish_task(broker):
    @broker.task
    async def publish_job_task(job_id: int):
        print(f"🚀 [PUBLISH] старт job {job_id}")
        tmp_path: str | None = None
        content_plan_item_id: int | None = None  # ← ШАГ A: запомним для синка

        # --- 1) job -> processing ---
        async with async_session_maker() as db:
            res = await db.execute(
                select(PublishJob).where(PublishJob.id == job_id))
            job = res.scalar_one_or_none()
            if not job:
                print(f"❌ [PUBLISH] job {job_id} не найден")
                return {"status": "failed", "error": "job not found"}
            job.status = "processing"
            db.add(job)
            await db.commit()
            # сохраняем нужные значения (объект отвяжется от сессии дальше)
            workspace_id = job.workspace_id
            platform = (job.platform or "").strip().lower()
            target_ref = job.target_ref
            media_asset_id = job.media_asset_id
            media_path = job.media_path
            media_url = job.media_url
            kind = (job.kind or "").strip().lower()
            _has_media = bool(job.media_path or job.media_asset_id or job.media_url)
            if not kind:
                kind = "video" if _has_media else "text"
            caption = job.caption
            title = job.title
            extra = job.extra or {}
            # hashtags модели нет — берём из extra (если положили), иначе []
            hashtags = extra.get("hashtags") if isinstance(extra, dict) else None
            if not isinstance(hashtags, list):
                hashtags = []
            content_plan_item_id = job.content_plan_item_id  # ← ШАГ A

        try:
            # --- 2) РЕЗОЛВ ТАРГЕТА (Ф1.1: единая точка, без хардкода) ---
            if not target_ref:
                raise RuntimeError("Не указан target_ref (id таргета)")

            async with async_session_maker() as db:
                try:
                    resolved = await resolve_publish_account(
                        db,
                        platform=platform,
                        target_id=target_ref,
                        workspace_id=workspace_id,
                    )
                except TargetError as te:
                    # понятная ошибка резолва → в error_message job
                    raise RuntimeError(str(te))

                account = resolved.account_obj
                requires_public_url = resolved.requires_public_url
                needs_db = resolved.needs_db
                print(f"🎯 [PUBLISH] job {job_id}: таргет «{resolved.display_name}» "
                      f"[{resolved.platform}] public_url={requires_public_url} needs_db={needs_db}")

            # --- 3) готовим медиа: локальный файл ИЛИ публичный URL (Ф1.2) ---
            # если попросили медиа-пост, но медиа нет — не падаем:
            # текст есть -> шлём текстом; текста нет -> честный fail.
            if kind in ("video", "photo") and not (media_path or media_asset_id or media_url):
                if (caption and caption.strip()) or (title and title.strip()):
                    kind = "text"
                else:
                    raise RuntimeError("Пустой пост: нет ни медиа, ни текста")

            local_path: str | None = media_path
            public_url: str | None = media_url

            if kind in ("video", "photo"):
                if requires_public_url:
                    # --- IG-путь: нужен публичный HTTPS URL, temp НЕ качаем ---
                    if not public_url:
                        # пробуем получить публичный URL из storage (Фаза 3.1)
                        if media_asset_id:
                            async with async_session_maker() as db:
                                res = await db.execute(
                                    select(MediaAsset).where(MediaAsset.id == media_asset_id))
                                asset = res.scalar_one_or_none()
                                if not asset:
                                    raise RuntimeError(f"MediaAsset id={media_asset_id} не найден")
                                storage_key = asset.storage_path
                            getter = getattr(storage_service, "get_public_url", None)
                            if callable(getter):
                                public_url = getter(storage_key)
                        if not public_url:
                            raise RuntimeError(
                                f"{resolved.platform} требует публичный URL медиа, "
                                f"а получить его пока нельзя (метод get_public_url — Фаза 3.1)"
                            )
                    print(f"🌐 [PUBLISH] job {job_id}: публичный URL готов → {public_url}")
                else:
                    # --- TG/YT-путь: локальный файл (как раньше) ---
                    if not local_path:
                        if not media_asset_id:
                            raise RuntimeError("Нет ни media_path, ни media_asset_id для медиа")
                        async with async_session_maker() as db:
                            res = await db.execute(
                                select(MediaAsset).where(MediaAsset.id == media_asset_id))
                            asset = res.scalar_one_or_none()
                            if not asset:
                                raise RuntimeError(f"MediaAsset id={media_asset_id} не найден")
                            storage_key = asset.storage_path
                            ext = (asset.file_name.split(".")[-1] if asset.file_name and "." in asset.file_name else "mp4")

                        os.makedirs("uploads/temp", exist_ok=True)
                        tmp_path = f"uploads/temp/publish_{job_id}.{ext}"
                        ok = await storage_service.download(storage_key, tmp_path)
                        if not ok or not os.path.exists(tmp_path):
                            raise RuntimeError(f"Не удалось скачать файл из storage: {storage_key}")
                        local_path = tmp_path
                        print(f"📥 [PUBLISH] job {job_id}: файл готов → {local_path}")

            # --- 4) публикуем (Ф1.3: db + extra + hashtags) ---
            kind_enum = MediaKind(kind) if kind in (k.value for k in MediaKind) else MediaKind.VIDEO
            request = PublishRequest(
                kind=kind_enum,
                media_path=local_path,
                media_url=public_url,
                caption=caption,
                title=title,
                hashtags=hashtags,
                extra=extra if isinstance(extra, dict) else {},
            )

            # db прокидываем только тем паблишерам, кому он нужен (YT/IG)
            if needs_db:
                async with async_session_maker() as db:
                    publisher = get_publisher(platform, account=account, db=db)
                    result = await publisher.publish(request)
            else:
                publisher = get_publisher(platform, account=account, db=None)
                result = await publisher.publish(request)

            print(f"📤 [PUBLISH] job {job_id}: success={result.success} "
                  f"id={result.external_id} url={result.external_url}")

            # --- 5) записываем результат job ---
            async with async_session_maker() as db:
                res = await db.execute(
                    select(PublishJob).where(PublishJob.id == job_id))
                job = res.scalar_one_or_none()
                if job:
                    if result.success:
                        job.status = "published"
                        job.external_id = result.external_id
                        job.external_url = result.external_url
                        job.published_at = datetime.now(timezone.utc)
                        job.error_message = None
                    else:
                        job.status = "failed"
                        job.error_message = (result.message or "unknown error")[:5000]
                    db.add(job)
                    await db.commit()

            # --- 5b) ШАГ A: синк content_plan_item (после коммита job) ---
            if result.success:
                await _sync_content_plan_item(
                    content_plan_item_id,
                    success=True,
                    published_url=result.external_url,
                )
            else:
                await _sync_content_plan_item(
                    content_plan_item_id,
                    success=False,
                    error=(result.message or "publish failed"),
                )

            return {
                "status": "published" if result.success else "failed",
                "job_id": job_id,
                "external_url": result.external_url,
            }

        except Exception as e:
            logger.exception("publish job %s failed", job_id)
            async with async_session_maker() as db:
                res = await db.execute(
                    select(PublishJob).where(PublishJob.id == job_id))
                job = res.scalar_one_or_none()
                if job:
                    job.status = "failed"
                    job.error_message = str(e)[:5000]
                    db.add(job)
                    await db.commit()
            # --- ШАГ A: синк content_plan_item на исключении ---
            await _sync_content_plan_item(
                content_plan_item_id,
                success=False,
                error=str(e),
            )
            print(f"❌ [PUBLISH] job {job_id} упал: {e}")
            return {"status": "failed", "error": str(e)[:500]}

        finally:
            # --- cleanup временного файла ---
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                    print(f"🧹 [PUBLISH] temp удалён: {tmp_path}")
                except Exception as ce:
                    print(f"⚠️ [PUBLISH] не удалось удалить temp: {ce}")

    return publish_job_task
