# ФАЙЛ: /opt/trendgen/backend/app/api/endpoints/sources.py
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.database import get_db
from app.models.workspace import WorkspaceMember
from app.schemas.source import (
    SourceCreate,
    SourceUpdate,
    SourceResponse,
    SourceDetailResponse,
    SourceListResponse,
    SourceListItem,
    SourceStatusUpdate,
    SourceStatusResponse,
    SourceAccountCreate,
    SourceAccountUpdate,
    SourceAccountResponse,
    SourceScheduleCreate,
    SourceScheduleUpdate,
    SourceScheduleResponse,
    SOURCE_TYPES,
    SOURCE_STATUSES,
)
from app.crud import crud_source
from app.api.auth import get_current_user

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


async def _get_source_or_404(db: AsyncSession, source_id: int):
    source = await crud_source.get_source(db, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Источник не найден")
    return source


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
@router.get("", response_model=SourceListResponse)
async def list_sources(
    workspace_id: int = Query(..., description="ID воркспейса"),
    source_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    is_active: Optional[bool] = Query(None),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Список источников воркспейса с фильтрами."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    if source_type and source_type not in SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестный source_type. Допустимо: {', '.join(SOURCE_TYPES)}",
        )

    if status_filter and status_filter not in SOURCE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестный status. Допустимо: {', '.join(SOURCE_STATUSES)}",
        )

    items, total = await crud_source.list_sources(
        db,
        workspace_id=workspace_id,
        source_type=source_type,
        status=status_filter,
        is_active=is_active,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )

    return SourceListResponse(
        items=[SourceListItem.model_validate(s) for s in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=SourceResponse, status_code=201)
async def create_source(
    source_in: SourceCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Создать источник (опционально с расписанием)."""
    await _ensure_workspace_access(db, source_in.workspace_id, current_user.id)
    try:
        new_source = await crud_source.create_source(db=db, obj_in=source_in)
        return new_source
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{source_id}", response_model=SourceDetailResponse)
async def get_source_detail(
    source_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Detail источника: аккаунты + расписания."""
    source = await crud_source.get_source_detail(db, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Источник не найден")

    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    return source


@router.put("/{source_id}", response_model=SourceResponse)
async def update_source(
    source_id: int,
    source_in: SourceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Обновить источник."""
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    if source_in.source_type and source_in.source_type not in SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестный source_type. Допустимо: {', '.join(SOURCE_TYPES)}",
        )
    if source_in.status and source_in.status not in SOURCE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестный status. Допустимо: {', '.join(SOURCE_STATUSES)}",
        )

    updated = await crud_source.update_source(db, source, source_in)
    return updated


@router.patch("/{source_id}/status", response_model=SourceStatusResponse)
async def patch_source_status(
    source_id: int,
    body: SourceStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Смена статуса источника (active / paused / error)."""
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    await crud_source.update_source_status(db, source, body.status)
    return SourceStatusResponse(id=source.id, status=source.status)


@router.delete("/{source_id}", status_code=204)
async def delete_source(
    source_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Удалить источник (каскадом удалятся аккаунты и расписания)."""
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    await crud_source.delete_source(db, source)
    return None


# ---------------------------------------------------------------------------
# Source Accounts (вложенные)
# ---------------------------------------------------------------------------
@router.get("/{source_id}/accounts", response_model=list[SourceAccountResponse])
async def list_source_accounts(
    source_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    return await crud_source.list_source_accounts(db, source_id)


@router.post(
    "/{source_id}/accounts",
    response_model=SourceAccountResponse,
    status_code=201,
)
async def create_source_account(
    source_id: int,
    account_in: SourceAccountCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    return await crud_source.create_source_account(db, source_id, account_in)


@router.put(
    "/{source_id}/accounts/{account_id}",
    response_model=SourceAccountResponse,
)
async def update_source_account(
    source_id: int,
    account_id: int,
    account_in: SourceAccountUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    account = await crud_source.get_source_account(db, account_id)
    if not account or account.source_id != source_id:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")

    return await crud_source.update_source_account(db, account, account_in)


@router.delete(
    "/{source_id}/accounts/{account_id}",
    status_code=204,
)
async def delete_source_account(
    source_id: int,
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    account = await crud_source.get_source_account(db, account_id)
    if not account or account.source_id != source_id:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")

    await crud_source.delete_source_account(db, account)
    return None


# ---------------------------------------------------------------------------
# Source Schedules (вложенные)
# ---------------------------------------------------------------------------
@router.get("/{source_id}/schedules", response_model=list[SourceScheduleResponse])
async def list_source_schedules(
    source_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    return await crud_source.list_source_schedules(db, source_id)


@router.post(
    "/{source_id}/schedules",
    response_model=SourceScheduleResponse,
    status_code=201,
)
async def create_source_schedule(
    source_id: int,
    schedule_in: SourceScheduleCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    return await crud_source.create_source_schedule(db, source_id, schedule_in)


@router.put(
    "/{source_id}/schedules/{schedule_id}",
    response_model=SourceScheduleResponse,
)
async def update_source_schedule(
    source_id: int,
    schedule_id: int,
    schedule_in: SourceScheduleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    schedule = await crud_source.get_source_schedule(db, schedule_id)
    if not schedule or schedule.source_id != source_id:
        raise HTTPException(status_code=404, detail="Расписание не найдено")

    return await crud_source.update_source_schedule(db, schedule, schedule_in)


@router.delete(
    "/{source_id}/schedules/{schedule_id}",
    status_code=204,
)
async def delete_source_schedule(
    source_id: int,
    schedule_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    schedule = await crud_source.get_source_schedule(db, schedule_id)
    if not schedule or schedule.source_id != source_id:
        raise HTTPException(status_code=404, detail="Расписание не найдено")

    await crud_source.delete_source_schedule(db, schedule)
    return None
