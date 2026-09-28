from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.workspace import Workspace, WorkspaceMember
from app.models.brand import BrandProfile
from app.crud import crud_workspace_settings
from app.schemas.workspace_settings import (
    WorkspaceSettingsOut,
    WorkspaceSettingsUpdate,
)
from app.services.ai_quota import ai_usage

router = APIRouter()


class WorkspaceOut(BaseModel):
    id: int
    name: str
    organization_id: int
    role: str

    class Config:
        from_attributes = True


async def _ensure_workspace_access(
    db: AsyncSession, workspace_id: int, user_id: int
) -> None:
    """Проверка членства в воркспейсе (единый стиль с trends.py)."""
    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к воркспейсу")


@router.get("/me", response_model=list[WorkspaceOut])
async def list_my_workspaces(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Воркспейсы текущего пользователя."""
    q = (
        select(WorkspaceMember)
        .where(WorkspaceMember.user_id == current_user.id)
        .options(selectinload(WorkspaceMember.workspace))
    )
    result = await db.execute(q)
    members = result.scalars().all()
    out: list[WorkspaceOut] = []
    for m in members:
        if not m.workspace:
            continue
        out.append(
            WorkspaceOut(
                id=m.workspace.id,
                name=m.workspace.name,
                organization_id=m.workspace.organization_id,
                role=m.role.value if hasattr(m.role, "value") else str(m.role),
            )
        )
    return out


# ===========================================================================
#  Настройки воркспейса (авто-pipeline, Шаг 3.5)
# ===========================================================================

@router.get("/{workspace_id}/settings", response_model=WorkspaceSettingsOut)
async def get_workspace_settings(
    workspace_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Текущие настройки воркспейса (создаёт дефолтные при первом обращении)."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    settings = await crud_workspace_settings.get_or_create_settings(db, workspace_id)
    return settings


@router.patch("/{workspace_id}/settings", response_model=WorkspaceSettingsOut)
async def update_workspace_settings(
    workspace_id: int,
    body: WorkspaceSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Частичное обновление настроек авто-pipeline."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    data = body.model_dump(exclude_unset=True)

    # Валидация: если задают бренд — он должен принадлежать этому воркспейсу.
    brand_id = data.get("auto_pipeline_brand_profile_id")
    if brand_id is not None:
        res = await db.execute(
            select(BrandProfile).where(
                BrandProfile.id == brand_id,
                BrandProfile.workspace_id == workspace_id,
            )
        )
        if not res.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail="Бренд-профиль не найден в этом воркспейсе",
            )

    settings = await crud_workspace_settings.update_settings(db, workspace_id, data)
    return settings


@router.get("/{workspace_id}/ai-usage")
async def get_ai_usage(
    workspace_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Глобальный дневной расход AI-квот проекта (rapidapi / vision / llm).

    Квоты общие на весь проект, но эндпоинт защищён членством в воркспейсе,
    чтобы данные не торчали публично.
    """
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await ai_usage()
