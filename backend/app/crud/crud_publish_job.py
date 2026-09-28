"""
CRUD для PublishJob (автопостинг).
Стиль: crud_video_render_job.py.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Sequence

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.publish_job import PublishJob


async def create_publish_job(
    db: AsyncSession,
    *,
    workspace_id: int,
    created_by_user_id: Optional[int],
    platform: str,
    target_ref: Optional[str] = None,
    generated_script_id: Optional[int] = None,
    media_asset_id: Optional[int] = None,
    kind: str = "video",
    title: Optional[str] = None,
    caption: Optional[str] = None,
    media_path: Optional[str] = None,
    media_url: Optional[str] = None,
    status: str = "queued",
    scheduled_at: Optional[datetime] = None,
    extra: Optional[dict] = None,
) -> PublishJob:
    job = PublishJob(
        workspace_id=workspace_id,
        created_by_user_id=created_by_user_id,
        platform=platform,
        target_ref=target_ref,
        generated_script_id=generated_script_id,
        media_asset_id=media_asset_id,
        kind=kind,
        title=title,
        caption=caption,
        media_path=media_path,
        media_url=media_url,
        status=status,
        scheduled_at=scheduled_at,
        extra=extra,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def get_publish_job(
    db: AsyncSession,
    job_id: int,
    *,
    workspace_id: Optional[int] = None,
) -> Optional[PublishJob]:
    stmt = select(PublishJob).where(PublishJob.id == job_id)
    if workspace_id is not None:
        stmt = stmt.where(PublishJob.workspace_id == workspace_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def list_publish_jobs(
    db: AsyncSession,
    *,
    workspace_id: int,
    platform: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Sequence[PublishJob]:
    stmt = select(PublishJob).where(PublishJob.workspace_id == workspace_id)
    if platform is not None:
        stmt = stmt.where(PublishJob.platform == platform)
    if status is not None:
        stmt = stmt.where(PublishJob.status == status)
    stmt = stmt.order_by(PublishJob.id.desc()).limit(limit).offset(offset)
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def count_publish_jobs(
    db: AsyncSession,
    *,
    workspace_id: int,
    platform: Optional[str] = None,
    status: Optional[str] = None,
) -> int:
    stmt = select(func.count(PublishJob.id)).where(
        PublishJob.workspace_id == workspace_id
    )
    if platform is not None:
        stmt = stmt.where(PublishJob.platform == platform)
    if status is not None:
        stmt = stmt.where(PublishJob.status == status)
    res = await db.execute(stmt)
    return int(res.scalar_one())


async def update_publish_job(
    db: AsyncSession,
    job: PublishJob,
    *,
    status: Optional[str] = None,
    external_id: Optional[str] = None,
    external_url: Optional[str] = None,
    error_message: Optional[str] = None,
    published_at: Optional[datetime] = None,
    caption: Optional[str] = None,
    title: Optional[str] = None,
    media_path: Optional[str] = None,
    target_ref: Optional[str] = None,
    set_published_now: bool = False,
) -> PublishJob:
    if status is not None:
        job.status = status
    if external_id is not None:
        job.external_id = external_id
    if external_url is not None:
        job.external_url = external_url
    if error_message is not None:
        job.error_message = error_message[:5000]
    if published_at is not None:
        job.published_at = published_at
    if set_published_now and job.published_at is None:
        job.published_at = datetime.now(timezone.utc)
    if caption is not None:
        job.caption = caption
    if title is not None:
        job.title = title
    if media_path is not None:
        job.media_path = media_path
    if target_ref is not None:
        job.target_ref = target_ref
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def delete_publish_job(
    db: AsyncSession,
    job_id: int,
    *,
    workspace_id: Optional[int] = None,
) -> bool:
    job = await get_publish_job(db, job_id, workspace_id=workspace_id)
    if not job:
        return False
    await db.delete(job)
    await db.commit()
    return True
