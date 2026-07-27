from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.workspace import WorkspaceMember
from app.models.brand import BrandProfile
from app.schemas.brand_profile import (
    BrandProfileCreate,
    BrandProfileUpdate,
    BrandProfileResponse,
)
from app.crud import crud_brand_profile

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


@router.get("", response_model=list[BrandProfileResponse])
async def list_brands(
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await crud_brand_profile.list_brand_profiles_by_workspace(db, workspace_id)


@router.post("", response_model=BrandProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_brand(
    body: BrandProfileCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, body.workspace_id, current_user.id)
    return await crud_brand_profile.create_brand_profile(db, body)


@router.get("/{brand_id}", response_model=BrandProfileResponse)
async def get_brand(
    brand_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    brand = await crud_brand_profile.get_brand_profile(db, brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile не найден")
    await _ensure_workspace_access(db, brand.workspace_id, current_user.id)
    return brand


@router.patch("/{brand_id}", response_model=BrandProfileResponse)
async def update_brand(
    brand_id: int,
    body: BrandProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    brand = await crud_brand_profile.get_brand_profile(db, brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile не найден")
    await _ensure_workspace_access(db, brand.workspace_id, current_user.id)
    return await crud_brand_profile.update_brand_profile(db, brand, body)


@router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brand(
    brand_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    brand = await crud_brand_profile.get_brand_profile(db, brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile не найден")
    await _ensure_workspace_access(db, brand.workspace_id, current_user.id)
    await crud_brand_profile.delete_brand_profile(db, brand)
    return None
