# ФАЙЛ: /opt/trendgen/backend/app/api/endpoints/trends.py
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app.crud import crud_creator_stats

from app.core.worker import transcribe_media_task, download_trend_video_task
from app.db.database import get_db
from app.models.transcript import Transcript
from app.models.trend_item import TrendItem
from app.models.workspace import WorkspaceMember
from app.schemas.trend_item import (
    TrendItemCreate,
    TrendItemResponse,
    TrendItemDetailResponse,
    TrendItemListResponse,
    TrendItemListItem,
    TrendItemStatusUpdate,
    TrendItemStatusResponse,
    TREND_STATUSES,
)
from app.schemas.transcript import TranscriptUpdate, TranscriptResponse
from app.schemas.media_asset import MediaAssetResponse
from app.crud import crud_trend_item
from app.crud.crud_media_asset import create_media_asset
from app.services.storage import storage_service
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


async def _load_baseline_map(
    db: AsyncSession, workspace_id: int, items, platform: Optional[str] = None
) -> dict:
    """Batch-загрузка creator baseline (avg_views) для набора трендов.

    Возвращает dict {(platform, author_username): avg_views}. Без N+1.
    Если статы нет — ключа просто не будет (множитель станет None).
    """
    baseline_map: dict[tuple[str, str], float] = {}
    keys = {
        (t.platform, t.author_username)
        for t in items
        if t.platform and t.author_username
    }
    if not keys:
        return baseline_map

    stats_list = await crud_creator_stats.list_by_workspace(
        db, workspace_id, platform=platform, limit=500
    )
    for s in stats_list:
        baseline_map[(s.platform, s.author_username)] = s.avg_views
    return baseline_map


@router.get("", response_model=TrendItemListResponse)
async def list_trends(
    workspace_id: int = Query(..., description="ID воркспейса"),
    platform: Optional[str] = Query(None),
    topic: Optional[str] = Query(None, description="Тема из viral analysis"),
    status_filter: Optional[str] = Query(None, alias="status"),
    source_type: Optional[str] = Query(None, description="точное значение source_type"),
    source_mode: Optional[str] = Query(None, description="auto (AI выбрал) | manual"),
    score_min: Optional[float] = Query(None, ge=0),
    score_max: Optional[float] = Query(None, le=100),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Список трендов (радар) с обновленными фильтрами и починкой сортировки"""
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    if status_filter and status_filter not in TREND_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Неизвестный status. Допустимо: {', '.join(TREND_STATUSES)}",
        )

    # source_mode: удобный тумблер ленты.
    #   auto   -> всё, что НЕ добавлено вручную (ролики из источников = AI выбрал)
    #   manual -> только вручную добавленные
    _source_type = source_type
    _exclude_source_type = None
    _auto_selected = None
    if source_mode == "auto":
        _auto_selected = True          # Вариант Б: только то, что AI сам отобрал и обработал
    elif source_mode == "manual":
        _source_type = "manual"        # строго ручные ролики

    items, total = await crud_trend_item.list_trend_items(
        db,
        workspace_id=workspace_id,
        platform=platform,
        topic=topic,
        status=status_filter,
        source_type=_source_type,
        exclude_source_type=_exclude_source_type,
        auto_selected=_auto_selected,
        score_min=score_min,
        score_max=score_max,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )

    # Creator baseline (Шаг 3.2): множитель views vs средних просмотров автора.
    baseline_map = await _load_baseline_map(db, workspace_id, items, platform=platform)

    return TrendItemListResponse(
        items=[
            TrendItemListItem(
                **crud_trend_item.trend_to_list_item(
                    t,
                    creator_baseline=baseline_map.get((t.platform, t.author_username)),
                )
            )
            for t in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/{trend_id}/status", response_model=TrendItemStatusResponse)
async def patch_trend_status(
    trend_id: int,
    body: TrendItemStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Ручная смена статуса тренда (ToDo 10.3)."""
    trend = await crud_trend_item.get_trend_item(db, trend_id)
    if not trend:
        raise HTTPException(status_code=404, detail="Тренд не найден")

    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)
    await crud_trend_item.update_trend_status(db, trend, body.status)
    return TrendItemStatusResponse(id=trend.id, status=trend.status)


@router.post("/manual", response_model=TrendItemResponse, status_code=201)
async def add_trend_manual(
    trend_in: TrendItemCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, trend_in.workspace_id, current_user.id)
    try:
        if not trend_in.author:
            trend_in.author = "Unknown"
        new_trend = await crud_trend_item.create_trend_item(db=db, obj_in=trend_in)
        
        # МАГИЯ АВТОСКАЧИВАНИЯ: Если при добавлении передали ссылку, триггерим воркер
        if new_trend.url:
            await download_trend_video_task.kiq(new_trend.id)

        return new_trend
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{trend_id}/media", response_model=MediaAssetResponse)
async def upload_trend_media(
    trend_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ALLOWED_MEDIA_TYPES = {
        "video/mp4": "video",
        "audio/mpeg": "audio",
        "audio/wav": "audio",
        "audio/m4a": "audio",
        "audio/x-m4a": "audio",
        "video/quicktime": "video",
    }

    if file.content_type not in ALLOWED_MEDIA_TYPES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Неподдерживаемый тип файла: {file.content_type}. "
                "Разрешены: mp4, mp3 (mpeg), wav, m4a."
            ),
        )

    file_type = ALLOWED_MEDIA_TYPES[file.content_type]

    query = select(TrendItem).where(TrendItem.id == trend_id)
    result = await db.execute(query)
    trend = result.scalar_one_or_none()
    if not trend:
        raise HTTPException(status_code=404, detail="Тренд не найден")

    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)

    storage_path = await storage_service.upload(file, directory=f"trends/{trend_id}")

    media_asset = await create_media_asset(
        db=db,
        workspace_id=trend.workspace_id,
        trend_item_id=trend.id,
        file_type=file_type,
        mime_type=file.content_type,
        file_name=file.filename,
        storage_path=storage_path,
        size_bytes=file_size,
    )

    if trend.status in ("new",):
        trend.status = "media_uploaded"
        db.add(trend)
        await db.commit()
        await db.refresh(trend)

    file_url = await storage_service.get_url(storage_path)
    # await transcribe_media_task.kiq(media_asset.id) # ОТКЛЮЧЕНО

    return {
        "id": media_asset.id,
        "workspace_id": media_asset.workspace_id,
        "trend_item_id": media_asset.trend_item_id,
        "file_type": media_asset.file_type,
        "mime_type": media_asset.mime_type,
        "file_name": media_asset.file_name,
        "storage_path": media_asset.storage_path,
        "duration_seconds": media_asset.duration_seconds,
        "size_bytes": media_asset.size_bytes,
        "created_at": media_asset.created_at,
        "url": file_url,
    }


@router.get("/{trend_id}", response_model=TrendItemDetailResponse)
async def get_trend_detail(
    trend_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Detail тренда: медиа + транскрипты. Только member workspace."""
    query = (
        select(TrendItem)
        .where(TrendItem.id == trend_id)
        .options(
            selectinload(TrendItem.media_assets),
            selectinload(TrendItem.transcripts),
        )
    )
    result = await db.execute(query)
    trend = result.scalar_one_or_none()
    if not trend:
        raise HTTPException(status_code=404, detail="Тренд не найден")

    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    # Creator baseline (Шаг 3.2): подтягиваем стату автора и считаем множитель.
    creator_avg_views = None
    multiplier = None
    if trend.platform and trend.author_username:
        stats = await crud_creator_stats.get_one(
            db, trend.workspace_id, trend.platform, trend.author_username
        )
        if stats:
            creator_avg_views = stats.avg_views
            views = trend.views or 0
            if stats.avg_views and stats.avg_views > 0 and views > 0:
                multiplier = round(views / stats.avg_views, 1)

    # Возвращаем через from_attributes + докидываем вычисляемые поля.
    payload = TrendItemDetailResponse.model_validate(trend)
    payload.trend_score_breakdown = trend.score_breakdown
    payload.creator_avg_views = creator_avg_views
    payload.views_vs_creator_baseline = multiplier
    return payload


@router.put("/transcripts/{transcript_id}", response_model=TranscriptResponse)
async def update_transcript(
    transcript_id: int,
    transcript_in: TranscriptUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Обновить текст/сегменты транскрипта. Только member workspace."""
    query = (
        select(Transcript)
        .where(Transcript.id == transcript_id)
        .options(selectinload(Transcript.trend_item))
    )
    result = await db.execute(query)
    transcript = result.scalar_one_or_none()
    if not transcript:
        raise HTTPException(status_code=404, detail="Транскрипт не найден")

    # доступ через trend → workspace
    trend = transcript.trend_item
    if trend is None:
        t_res = await db.execute(
            select(TrendItem).where(TrendItem.id == transcript.trend_item_id)
        )
        trend = t_res.scalar_one_or_none()
    if not trend:
        raise HTTPException(status_code=404, detail="Тренд транскрипта не найден")

    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    transcript.text = transcript_in.text
    transcript.segments = transcript_in.segments
    await db.commit()
    await db.refresh(transcript)
    return transcript


# --- ПАТЧ: РУЧНАЯ ТРАНСКРИБАЦИЯ ---
from app.core.worker import transcribe_media_task
from app.models.media_asset import MediaAsset
from sqlalchemy.future import select

@router.post("/{trend_id}/transcribe")
async def trigger_transcription_manual(
    trend_id: int,
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(MediaAsset).where(MediaAsset.trend_item_id == trend_id).order_by(MediaAsset.id.desc()))
    media = result.scalars().first()
    
    if not media:
        raise HTTPException(status_code=404, detail="Медиафайл не найден. Сначала загрузите или скачайте видео.")
        
    await transcribe_media_task.kiq(media.id)
    return {"status": "ok", "message": "Транскрибация запущена"}
