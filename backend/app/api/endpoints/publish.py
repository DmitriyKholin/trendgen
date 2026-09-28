"""
Endpoints автопостинга.
POST /publish            — создать задачу публикации и поставить в очередь
GET  /publish/targets    — единый список целей (Telegram + YouTube + Instagram)
GET  /publish/jobs       — список задач публикации (по workspace)
GET  /publish/jobs/{id}  — статус одной задачи

Стиль: video_factory.py (_ensure_workspace_access, get_db, get_current_user, .kiq).

Ф5.1 (рефакторинг): Telegram-хардкод убран. POST /publish теперь мультиплатформенный:
принимает platform + target_id. Валидация таргета — через targets.validate_target.
Сохранена обратная совместимость: старое поле telegram_target_id маппится в
platform="telegram". hashtags кладутся в extra["hashtags"] (воркер читает оттуда).
"""
from __future__ import annotations

from typing import Optional, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.workspace import WorkspaceMember
from app.models.media_asset import MediaAsset
from app.crud import crud_publish_job
from app.schemas.publish_job import PublishJobResponse, Platform
from app.services.publishing import targets as publish_targets

router = APIRouter()


async def _ensure_workspace_access(
    db: AsyncSession, workspace_id: int, user_id: int
) -> None:
    res = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if res.scalar_one_or_none() is None:
        raise HTTPException(status_code=403, detail="Нет доступа к этому workspace")


class PublishCreate(BaseModel):
    """Тело POST /publish (Ф5.1, мультиплатформа).

    Новый контракт: platform + target_id. Старое поле telegram_target_id
    поддерживается как legacy-алиас (мапится в platform="telegram") —
    уберём в Фазе 6, когда фронт полностью переедет.
    """
    # --- новый контракт ---
    platform: Optional[Platform] = None
    target_id: Optional[int] = None

    media_asset_id: Optional[int] = None
    media_path: Optional[str] = None
    caption: Optional[str] = None
    title: Optional[str] = None
    kind: str = "video"
    hashtags: list[str] = Field(default_factory=list)
    extra: Optional[dict[str, Any]] = None

    # --- legacy (старый фронт) ---
    telegram_target_id: Optional[int] = None

    @model_validator(mode="after")
    def _apply_legacy_alias(self) -> "PublishCreate":
        # Если пришёл старый telegram_target_id — маппим в новый контракт.
        if self.telegram_target_id is not None:
            if self.platform is None:
                self.platform = "telegram"
            if self.target_id is None:
                self.target_id = self.telegram_target_id
        # После маппинга оба ключевых поля обязаны быть заданы.
        if self.platform is None:
            raise ValueError("Не указана платформа (platform)")
        if self.target_id is None:
            raise ValueError("Не указан таргет (target_id)")
        return self


@router.post("", response_model=PublishJobResponse,
             status_code=status.HTTP_201_CREATED)
async def create_publish(
    payload: PublishCreate,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    platform = (payload.platform or "").strip().lower()
    kind = (payload.kind or "video").strip().lower()

    # --- 1) валидация таргета через единый резолвер (без хардкода) ---
    try:
        await publish_targets.validate_target(
            db, platform=platform, target_id=payload.target_id,
            workspace_id=workspace_id,
        )
    except publish_targets.TargetError as te:
        # not found / отключён / чужой воркспейс → 400 с понятным текстом
        raise HTTPException(status_code=400, detail=str(te))

    # --- 2) требования к медиа по платформе ---
    if kind in ("video", "photo"):
        # IG требует media_asset_id (public URL воркер берёт из него)
        if platform == "instagram" and not payload.media_asset_id:
            raise HTTPException(
                status_code=400,
                detail="Для Instagram нужен media_asset_id (публичный URL берётся из него)",
            )
        # для остальных — годится media_asset_id или локальный media_path
        if not payload.media_asset_id and not payload.media_path:
            raise HTTPException(
                status_code=400,
                detail="Нужен media_asset_id или media_path для медиа",
            )
        # если дан media_asset_id — проверим принадлежность workspace
        if payload.media_asset_id:
            res = await db.execute(
                select(MediaAsset).where(
                    MediaAsset.id == payload.media_asset_id,
                    MediaAsset.workspace_id == workspace_id,
                )
            )
            if res.scalar_one_or_none() is None:
                raise HTTPException(status_code=404, detail="MediaAsset не найден")

    # --- 3) собираем extra: пользовательский extra + hashtags ---
    # hashtags в БД нет отдельной колонкой → уезжают в extra["hashtags"],
    # откуда их читает воркер (publish_task.py).
    extra: dict[str, Any] = dict(payload.extra or {})
    if payload.hashtags:
        extra["hashtags"] = payload.hashtags

    # --- 4) создаём job и ставим в очередь ---
    job = await crud_publish_job.create_publish_job(
        db,
        workspace_id=workspace_id,
        created_by_user_id=current_user.id,
        platform=platform,
        target_ref=str(payload.target_id),
        media_asset_id=payload.media_asset_id,
        media_path=payload.media_path,
        kind=kind,
        title=payload.title,
        caption=payload.caption,
        status="queued",
        extra=extra or None,
    )

    from app.core.worker import publish_job_task
    await publish_job_task.kiq(job.id)

    return job


@router.get("/targets")
async def list_publish_targets(
    workspace_id: int = Query(..., description="ID воркспейса"),
    platform: Optional[str] = Query(
        None, description="Фильтр по платформе: telegram|youtube|instagram"
    ),
    only_active: bool = Query(
        False, description="Только активные таргеты"
    ),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Единый список таргетов воркспейса (Telegram + YouTube + Instagram).

    Фаза 4/5: используется шитом публикации, чтобы показывать правильные
    каналы под платформу. Источник правды — targets.list_all_targets.
    """
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    targets = await publish_targets.list_all_targets(db, workspace_id)

    p = (platform or "").strip().lower()
    result = []
    for t in targets:
        if p and t.platform != p:
            continue
        if only_active and not t.is_active:
            continue
        result.append(t.as_dict())
    return result


@router.get("/jobs", response_model=list[PublishJobResponse])
async def list_jobs(
    workspace_id: int = Query(...),
    platform: Optional[str] = Query(None),
    job_status: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    jobs = await crud_publish_job.list_publish_jobs(
        db, workspace_id=workspace_id, platform=platform,
        status=job_status, limit=limit, offset=offset,
    )
    return jobs


@router.get("/jobs/{job_id}", response_model=PublishJobResponse)
async def get_job(
    job_id: int,
    workspace_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    job = await crud_publish_job.get_publish_job(
        db, job_id, workspace_id=workspace_id)
    if not job:
        raise HTTPException(status_code=404, detail="Задача публикации не найдена")
    return job
