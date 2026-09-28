"""CRUD для VideoRenderJob (Фаза 8.1)."""
from __future__ import annotations

from typing import Optional, Any

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video_render_job import VideoRenderJob


async def create_render_job(
    db: AsyncSession,
    *,
    workspace_id: int,
    format: str,
    style: str = "minimal",
    topic: Optional[str] = None,
    voice: Optional[str] = None,
    music_on: bool = True,
    source_ref: str = "manual",
    generated_script_id: Optional[int] = None,
    media_asset_id: Optional[int] = None,
    created_by_user_id: Optional[int] = None,
    scenes: Optional[list[dict[str, Any]]] = None,
) -> VideoRenderJob:
    """Создать джобу рендера в статусе queued."""
    job = VideoRenderJob(
        workspace_id=workspace_id,
        format=format,
        style=style,
        topic=topic,
        voice=voice,
        music_on=music_on,
        source_ref=source_ref,
        generated_script_id=generated_script_id,
        media_asset_id=media_asset_id,
        created_by_user_id=created_by_user_id,
        scenes=scenes,
        status="queued",
        progress=0,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def get_render_job(
    db: AsyncSession,
    job_id: int,
    *,
    workspace_id: Optional[int] = None,
) -> Optional[VideoRenderJob]:
    """Получить джобу. Если задан workspace_id — с проверкой владения."""
    stmt = select(VideoRenderJob).where(VideoRenderJob.id == job_id)
    if workspace_id is not None:
        stmt = stmt.where(VideoRenderJob.workspace_id == workspace_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def list_render_jobs(
    db: AsyncSession,
    workspace_id: int,
    *,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[VideoRenderJob]:
    """Список джоб воркспейса (свежие сверху), опц. фильтр по статусу."""
    stmt = (
        select(VideoRenderJob)
        .where(VideoRenderJob.workspace_id == workspace_id)
        .order_by(VideoRenderJob.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if status:
        stmt = stmt.where(VideoRenderJob.status == status)
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def count_render_jobs(
    db: AsyncSession,
    workspace_id: int,
    *,
    status: Optional[str] = None,
) -> int:
    stmt = select(func.count(VideoRenderJob.id)).where(
        VideoRenderJob.workspace_id == workspace_id)
    if status:
        stmt = stmt.where(VideoRenderJob.status == status)
    res = await db.execute(stmt)
    return int(res.scalar() or 0)


async def update_job_status(
    db: AsyncSession,
    job_id: int,
    *,
    status: Optional[str] = None,
    progress: Optional[int] = None,
    error_message: Optional[str] = None,
    output_path: Optional[str] = None,
    media_asset_id: Optional[int] = None,
    music_path: Optional[str] = None,
    scenes: Optional[Any] = None,
) -> Optional[VideoRenderJob]:
    """Атомарный апдейт полей джобы (для render_task и retry)."""
    res = await db.execute(
        select(VideoRenderJob).where(VideoRenderJob.id == job_id))
    job = res.scalar_one_or_none()
    if not job:
        return None
    if status is not None:
        job.status = status
    if progress is not None:
        job.progress = progress
    if error_message is not None:
        job.error_message = error_message
    if output_path is not None:
        job.output_path = output_path
    if media_asset_id is not None:
        job.media_asset_id = media_asset_id
    if music_path is not None:
        job.music_path = music_path
    if scenes is not None:
        job.scenes = scenes
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def delete_render_job(
    db: AsyncSession,
    job_id: int,
    *,
    workspace_id: int,
) -> bool:
    """Удалить джобу (с проверкой владения)."""
    job = await get_render_job(db, job_id, workspace_id=workspace_id)
    if not job:
        return False
    await db.delete(job)
    await db.commit()
    return True
