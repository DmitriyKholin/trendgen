from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.workspace import Workspace, WorkspaceMember

router = APIRouter()


class WorkspaceOut(BaseModel):
    id: int
    name: str
    organization_id: int
    role: str

    class Config:
        from_attributes = True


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
