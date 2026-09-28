"""
Финальное звено: VideoRenderJob -> готовый mp4 в хранилище.

Регистрируется в воркере одной строкой:
    from app.services.video.render_task import register_render_task
    render_video_task = register_render_task(broker)

Ничего существующего не трогает — только читает/пишет VideoRenderJob.
"""
from __future__ import annotations

import os
import shutil
import logging

from sqlalchemy import select

from app.db.database import async_session_maker
from app.models.video_render_job import VideoRenderJob
from app.services.storage import storage_service
from app.services.video.orchestrator import assemble_video
from app.crud.crud_media_asset import create_media_asset

logger = logging.getLogger(__name__)


async def _set(db, job, **fields):
    for k, v in fields.items():
        setattr(job, k, v)
    db.add(job)
    await db.commit()


def _safe_cleanup_workdir(job_id: int):
    """Удаляет uploads/jobs/job_{id} при любом исходе (fail-soft)."""
    wd = os.path.join("uploads/jobs", f"job_{job_id}")
    try:
        if os.path.isdir(wd):
            shutil.rmtree(wd)
            print(f"🧹 [RENDER] workdir очищен (fail-path): {wd}")
    except Exception as ce:
        print(f"⚠️ [RENDER] не удалось очистить workdir {wd}: {ce}")


def register_render_task(broker):
    """Регистрирует render_video_task на переданном taskiq-брокере."""

    @broker.task
    async def render_video_task(job_id: int):
        print(f"🎬 [RENDER] START job_id={job_id}")
        async with async_session_maker() as db:
            res = await db.execute(
                select(VideoRenderJob).where(VideoRenderJob.id == job_id))
            job = res.scalar_one_or_none()
            if not job:
                print(f"❌ [RENDER] job {job_id} не найдена")
                return {"status": "failed", "error": "job not found"}
            if job.status in ("processing", "completed"):
                print(f"⏭️ [RENDER] job {job_id} уже '{job.status}' — пропуск")
                return {"status": "skipped", "reason": f"already_{job.status}"}

            workspace_id = job.workspace_id
            topic = (job.topic or "").strip()
            fmt = job.format
            style = job.style
            voice = job.voice
            await _set(db, job, status="processing", progress=5,
                       error_message=None)

        if not topic:
            async with async_session_maker() as db:
                res = await db.execute(
                    select(VideoRenderJob).where(VideoRenderJob.id == job_id))
                job = res.scalar_one_or_none()
                await _set(db, job, status="failed", progress=0,
                           error_message="empty topic")
            return {"status": "failed", "error": "empty topic"}

        # --- сам конвейер (Ф2-6) ---
        try:
            async with async_session_maker() as db:
                result = await assemble_video(
                    db,
                    workspace_id=workspace_id,
                    topic=topic,
                    format_key=fmt,
                    job_id=f"job_{job_id}",
                    style_override=style,
                    voice_override=voice,
                )
        except Exception as e:
            logger.exception("render job %s failed", job_id)
            async with async_session_maker() as db:
                res = await db.execute(
                    select(VideoRenderJob).where(VideoRenderJob.id == job_id))
                job = res.scalar_one_or_none()
                if job:
                    await _set(db, job, status="failed", progress=0,
                               error_message=str(e)[:1000])
            print(f"❌ [RENDER] job {job_id} упал: {e}")
            _safe_cleanup_workdir(job_id)
            return {"status": "failed", "error": str(e)[:500]}

        # --- заливка результата в хранилище ---
        print(f"📤 [RENDER] job {job_id}: заливаю mp4 в storage...")
        try:
            storage_path = await storage_service.upload_local_file(
                result.video_path, directory=f"renders/{workspace_id}")
        except Exception as e:
            logger.exception("upload failed job %s", job_id)
            async with async_session_maker() as db:
                res = await db.execute(
                    select(VideoRenderJob).where(VideoRenderJob.id == job_id))
                job = res.scalar_one_or_none()
                if job:
                    await _set(db, job, status="failed", progress=90,
                               error_message=f"upload: {e}"[:1000])
            _safe_cleanup_workdir(job_id)
            return {"status": "failed", "error": f"upload: {e}"[:500]}

        # --- 7.1: регистрируем результат как MediaAsset (входит в систему) ---
        file_size = os.path.getsize(result.video_path) if os.path.exists(result.video_path) else 0
        media_asset_id = None
        async with async_session_maker() as db:
            try:
                asset = await create_media_asset(
                    db=db,
                    workspace_id=workspace_id,
                    trend_item_id=None,              # ручная тема -> без тренда
                    file_type="video",
                    mime_type="video/mp4",
                    file_name=os.path.basename(storage_path),
                    storage_path=storage_path,
                    size_bytes=file_size,
                )
                # duration_seconds нет в сигнатуре create -> проставим отдельно
                asset.duration_seconds = result.duration
                db.add(asset)
                await db.commit()
                media_asset_id = asset.id
                print(f"💾 [RENDER] MediaAsset id={media_asset_id} создан")
            except Exception as ma_e:
                # fail-soft: даже если MediaAsset не создался, ролик готов в storage
                await db.rollback()
                print(f"⚠️ [RENDER] MediaAsset не создан (не критично): {ma_e}")

        # --- финализация записи джобы ---
        async with async_session_maker() as db:
            res = await db.execute(
                select(VideoRenderJob).where(VideoRenderJob.id == job_id))
            job = res.scalar_one_or_none()
            await _set(
                db, job,
                status="completed", progress=100,
                output_path=storage_path,
                media_asset_id=media_asset_id,
                music_path=(result.meta or {}).get("music_path"),
                scenes=result.meta,
            )

        # --- чистим workdir (артефакты уже в storage) ---
        try:
            if os.path.isdir(result.workdir):
                shutil.rmtree(result.workdir)
                print(f"🧹 [RENDER] workdir очищен: {result.workdir}")
        except Exception as ce:
            print(f"⚠️ [RENDER] не удалось очистить workdir: {ce}")

        print(f"✅ [RENDER] job {job_id} DONE → {storage_path} "
              f"({result.duration}s)")
        return {
            "status": "completed", "job_id": job_id,
            "output_path": storage_path, "duration": result.duration,
        }

    return render_video_task
