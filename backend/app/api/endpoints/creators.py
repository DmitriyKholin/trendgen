from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.workspace import WorkspaceMember
from app.schemas.creator_stats import CreatorStatsResponse
from app.crud import crud_creator_stats

router = APIRouter()


async def _ensure_workspace_access(
    db: AsyncSession, workspace_id: int, user_id: int
) -> None:
    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к воркспейсу")


@router.get("", response_model=list[CreatorStatsResponse])
async def list_creators(
    workspace_id: int = Query(..., description="ID воркспейса"),
    platform: str | None = Query(None, description="Фильтр по платформе"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await crud_creator_stats.list_by_workspace(
        db, workspace_id, platform=platform, limit=limit, offset=offset
    )


@router.get("/{platform}/{author_username}", response_model=CreatorStatsResponse)
async def get_creator(
    platform: str,
    author_username: str,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    stats = await crud_creator_stats.get_one(
        db, workspace_id, platform, author_username
    )
    if stats is None:
        raise HTTPException(status_code=404, detail="Автор не найден")
    return stats
