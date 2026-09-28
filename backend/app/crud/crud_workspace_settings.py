"""CRUD для WorkspaceSettings. Гарантирует «get-or-create» (1-к-1 с workspace)."""
from __future__ import annotations

from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_settings import WorkspaceSettings


async def get_settings(db: AsyncSession, workspace_id: int) -> WorkspaceSettings | None:
    res = await db.execute(
        select(WorkspaceSettings).where(WorkspaceSettings.workspace_id == workspace_id)
    )
    return res.scalar_one_or_none()


async def get_or_create_settings(db: AsyncSession, workspace_id: int) -> WorkspaceSettings:
    """Возвращает настройки воркспейса, создавая дефолтные при первом обращении."""
    settings = await get_settings(db, workspace_id)
    if settings is not None:
        return settings

    settings = WorkspaceSettings(workspace_id=workspace_id)
    db.add(settings)
    await db.commit()
    await db.refresh(settings)
    return settings


async def update_settings(
    db: AsyncSession,
    workspace_id: int,
    data: dict,
) -> WorkspaceSettings:
    """Частичное обновление. data — dict только с переданными полями."""
    settings = await get_or_create_settings(db, workspace_id)
    for key, value in data.items():
        setattr(settings, key, value)
    db.add(settings)
    await db.commit()
    await db.refresh(settings)
    return settings
