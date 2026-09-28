from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.auth import get_current_user
from app.crud import crud_content_plan_item
from app.crud.crud_generated_script import get_generated_script
from app.services.publishing import targets as publish_targets
from app.db.database import get_db
from app.models.content_plan_item import ContentPlanItem, ContentPlanStatus
from app.models.workspace import WorkspaceMember
from app.schemas.content_plan_item import (
    CancelScheduleRequest,
    ContentPlanItemCreate,
    ContentPlanItemFromScriptRequest,
    ContentPlanItemListResponse,
    ContentPlanItemResponse,
    ContentPlanItemStatusUpdate,
    ContentPlanItemUpdate,
    SchedulePublishRequest,
)

router = APIRouter()


# Статусы, из которых разрешено ставить в очередь на публикацию.
_SCHEDULABLE_STATUSES = {
    ContentPlanStatus.ready_to_publish,
    ContentPlanStatus.publish_failed,
    ContentPlanStatus.scheduled,  # перепланирование времени
}
# Платформы с реальным publisher (пока только telegram; инста/ютуб — задел на будущее).
_SUPPORTED_AUTOPUBLISH_PLATFORMS = {"telegram", "youtube", "instagram"}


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


async def _get_item_or_404(
    db: AsyncSession, item_id: int
) -> ContentPlanItem:
    item = await crud_content_plan_item.get_content_plan_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Пункт контент-плана не найден")
    return item


@router.post(
    "",
    response_model=ContentPlanItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_item(
    body: ContentPlanItemCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Создать пункт контент-плана вручную."""
    await _ensure_workspace_access(db, body.workspace_id, current_user.id)

    if body.generated_script_id is not None:
        script = await get_generated_script(db, body.generated_script_id)
        if not script:
            raise HTTPException(status_code=404, detail="Сценарий не найден")
        if script.workspace_id != body.workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Сценарий из другого воркспейса",
            )

    return await crud_content_plan_item.create_content_plan_item(db, body)


@router.get(
    "",
    response_model=ContentPlanItemListResponse,
)
async def list_items(
    workspace_id: int = Query(..., description="ID воркспейса"),
    status_filter: Optional[ContentPlanStatus] = Query(
        default=None, alias="status"
    ),
    platform: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    responsible_user_id: Optional[int] = None,
    generated_script_id: Optional[int] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Список пунктов контент-плана с фильтрами."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    items = await crud_content_plan_item.list_content_plan_items(
        db,
        workspace_id,
        status=status_filter,
        platform=platform,
        date_from=date_from,
        date_to=date_to,
        responsible_user_id=responsible_user_id,
        generated_script_id=generated_script_id,
        limit=limit,
        offset=offset,
    )
    return ContentPlanItemListResponse(
        items=items,
        count=len(items),
        message="ok",
    )


@router.get(
    "/{item_id}",
    response_model=ContentPlanItemResponse,
)
async def get_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    item = await _get_item_or_404(db, item_id)
    await _ensure_workspace_access(db, item.workspace_id, current_user.id)
    return item


@router.patch(
    "/{item_id}",
    response_model=ContentPlanItemResponse,
)
async def patch_item(
    item_id: int,
    body: ContentPlanItemUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    item = await _get_item_or_404(db, item_id)
    await _ensure_workspace_access(db, item.workspace_id, current_user.id)

    if (
        body.generated_script_id is not None
        and body.generated_script_id != item.generated_script_id
    ):
        script = await get_generated_script(db, body.generated_script_id)
        if not script:
            raise HTTPException(status_code=404, detail="Сценарий не найден")
        if script.workspace_id != item.workspace_id:
            raise HTTPException(
                status_code=400,
                detail="Сценарий из другого воркспейса",
            )

    return await crud_content_plan_item.update_content_plan_item(db, item, body)


@router.post(
    "/{item_id}/status",
    response_model=ContentPlanItemResponse,
)
async def change_status(
    item_id: int,
    body: ContentPlanItemStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Сменить статус production pipeline."""
    item = await _get_item_or_404(db, item_id)
    await _ensure_workspace_access(db, item.workspace_id, current_user.id)
    return await crud_content_plan_item.set_content_plan_status(
        db, item, body.status
    )


@router.post(
    "/{item_id}/schedule-publish",
    response_model=ContentPlanItemResponse,
)
async def schedule_publish(
    item_id: int,
    body: SchedulePublishRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Ф10.1: поставить пункт в очередь на автопубликацию (status=scheduled)."""
    item = await _get_item_or_404(db, item_id)
    await _ensure_workspace_access(db, item.workspace_id, current_user.id)

    # Ф6: платформу можно переопределить из body (мультиплатформенное
    # планирование). Если не передана — берём текущую платформу пункта.
    platform = ((body.platform or item.platform) or "").strip().lower()
    if platform not in _SUPPORTED_AUTOPUBLISH_PLATFORMS:
        raise HTTPException(
            status_code=501,
            detail=(
                f"Автопубликация в '{item.platform}' пока не поддержана "
                f"(доступно: {', '.join(sorted(_SUPPORTED_AUTOPUBLISH_PLATFORMS))})"
            ),
        )

    if item.status not in _SCHEDULABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Нельзя запланировать из статуса '{item.status.value}'. "
                f"Допустимо: {', '.join(s.value for s in _SCHEDULABLE_STATUSES)}"
            ),
        )

    # Фаза 4: мгновенная валидация ещё на этапе планирования,
    # чтобы юзер узнал об ошибке сразу в UI, а не через 2 мин в publish_failed.

    # медиа — итоговое (из body приоритетнее, иначе то, что уже на пункте)
    effective_media_id = body.media_asset_id or item.media_asset_id
    if publish_targets.requires_media(platform) and not effective_media_id:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Для '{platform}' обязателен медиафайл (media_asset_id): "
                f"публикация без видео невозможна"
            ),
        )

    # таргет: существует / активен / принадлежит этому воркспейсу
    try:
        await publish_targets.validate_target(
            db,
            platform=platform,
            target_id=body.publish_target_id,
            workspace_id=item.workspace_id,
        )
    except publish_targets.TargetError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return await crud_content_plan_item.set_scheduled(
        db,
        item,
        scheduled_at=body.scheduled_at,
        publish_target_id=body.publish_target_id,
        platform=platform,
        media_asset_id=body.media_asset_id,
        publish_extra=body.publish_extra,
    )


@router.post(
    "/{item_id}/cancel-schedule",
    response_model=ContentPlanItemResponse,
)
async def cancel_schedule(
    item_id: int,
    body: CancelScheduleRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Ф10.1: отменить запланированную публикацию (пока не ушла в работу)."""
    item = await _get_item_or_404(db, item_id)
    await _ensure_workspace_access(db, item.workspace_id, current_user.id)

    if item.status != ContentPlanStatus.scheduled:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Отменить можно только из статуса 'scheduled' "
                f"(сейчас '{item.status.value}')"
            ),
        )

    return await crud_content_plan_item.cancel_scheduled(
        db, item, to_status=body.to_status
    )


@router.post(
    "/from-script/{script_id}",
    response_model=ContentPlanItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_from_script(
    script_id: int,
    body: ContentPlanItemFromScriptRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Один клик: сценарий → пункт контент-плана.
    """
    script = await get_generated_script(db, script_id)
    if not script:
        raise HTTPException(status_code=404, detail="Сценарий не найден")
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)

    return await crud_content_plan_item.create_from_script(
        db,
        script,
        planned_date=body.planned_date,
        platform=body.platform,
        responsible_user_id=body.responsible_user_id,
        notes=body.notes,
        status=body.status,
    )


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_item(
    item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    item = await _get_item_or_404(db, item_id)
    await _ensure_workspace_access(db, item.workspace_id, current_user.id)
    await crud_content_plan_item.delete_content_plan_item(db, item)
    return None