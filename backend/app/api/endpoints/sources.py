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
    SourceVideoItem,
    SourceVideoListResponse,
)
from app.crud import crud_source, crud_trend_item
from app.api.auth import get_current_user
from app.schemas.source import (
    # ... существующие ...
    TelegramLinkSessionRequest,
    TelegramLinkSessionResponse,
    TelegramFetchResponse,
    TelegramPostToScriptRequest,
    TelegramPostToScriptResponse,
    TelegramImportPostRequest,
    TelegramImportPostResponse,
)
from app.services import telegram_service, source_sync
from app.services.quota import QuotaError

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

@router.get("/{source_id}/videos", response_model=SourceVideoListResponse)
async def list_source_videos(
    source_id: int,
    sort_by: str = Query("published_at"),
    sort_order: str = Query("desc"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Ролики, подтянутые из источника (превью + метрики для карточек)."""
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    items, total = await crud_trend_item.list_trend_items_by_source(
        db,
        source_id=source_id,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )
    return SourceVideoListResponse(
        items=[SourceVideoItem.model_validate(t) for t in items],
        total=total,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
def _ensure_telegram(source) -> None:
    if source.source_type != "telegram_channel":
        raise HTTPException(
            status_code=400,
            detail=f"Источник не telegram_channel (тип: {source.source_type})",
        )


@router.post(
    "/{source_id}/telegram/link-session",
    response_model=TelegramLinkSessionResponse,
)
async def telegram_link_session(
    source_id: int,
    payload: TelegramLinkSessionRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    _ensure_telegram(source)

    await telegram_service.link_session(db, source, payload.session_string)
    return TelegramLinkSessionResponse()


@router.post(
    "/{source_id}/telegram/fetch",
    response_model=TelegramFetchResponse,
)
async def telegram_fetch(
    source_id: int,
    limit: int = Query(20, ge=1, le=100),
    query: Optional[str] = Query(None, description="Переопределить канал (по умолчанию из source)"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    _ensure_telegram(source)

    # query по умолчанию берём из настроек источника (url/username/handle)
    effective_query = query or source.query or source.url
    if not effective_query:
        raise HTTPException(status_code=400, detail="Не указан канал (query) и его нет в источнике")

    try:
        profile, items = await telegram_service.fetch_profile_and_items(
            source, effective_query, limit=limit
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Ошибка парсинга Telegram: {e}")

    return TelegramFetchResponse(profile=profile, items_count=len(items), items=items)


@router.post(
    "/{source_id}/telegram/post-to-script",
    response_model=TelegramPostToScriptResponse,
)
async def telegram_post_to_script(
    source_id: int,
    payload: TelegramPostToScriptRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    _ensure_telegram(source)

    try:
        item = await telegram_service.post_to_script(source, payload.url)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Ошибка получения поста: {e}")

    return TelegramPostToScriptResponse(item=item)

@router.post(
    "/{source_id}/telegram/import-post",
    response_model=TelegramImportPostResponse,
)
async def telegram_import_post(
    source_id: int,
    payload: TelegramImportPostRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Импорт Telegram-поста как тренд (TrendItem + Transcript с текстом поста)."""
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)
    _ensure_telegram(source)

    try:
        trend, already_existed = await telegram_service.import_post_as_trend(
            db, source, payload.url
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Ошибка импорта поста: {e}")

    return TelegramImportPostResponse(
        trend_item_id=trend.id,
        url=trend.url,
        already_existed=already_existed,
        message="Пост уже был импортирован ранее" if already_existed else "Пост импортирован",
    )


@router.post("/{source_id}/sync")
async def sync_source_endpoint(
    source_id: int,
    limit: int = Query(20, ge=1, le=100),
    background: bool = Query(
        False,
        description="True — поставить синк в очередь (не ждать результат)",
    ),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Синхронизировать источник: подтянуть свежие ролики в Тренд-радар.

    Дедуп по url: новые -> created, существующие -> обновление метрик/score.
    • background=False (по умолчанию) — синхронно, вернёт created/updated/total.
    • background=True — поставит задачу в очередь Taskiq, вернёт task_id.
    """
    source = await _get_source_or_404(db, source_id)
    await _ensure_workspace_access(db, source.workspace_id, current_user.id)

    if background:
        # Ленивый импорт, чтобы не тащить воркер в API на уровне модуля
        from app.core.worker import sync_source_items_task
        task = await sync_source_items_task.kiq(source.id, limit)
        return {
            "source_id": source.id,
            "status": "queued",
            "task_id": task.task_id,
            "message": "Синхронизация поставлена в очередь",
        }

    try:
        result = await source_sync.sync_source(db, source, limit=limit)
    except QuotaError as e:
        raise HTTPException(status_code=429, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Ошибка синхронизации источника: {e}")

    return {
        "source_id": source.id,
        "status": source.status,
        "created": result["created"],
        "updated": result["updated"],
        "total": result["total"],
    }
