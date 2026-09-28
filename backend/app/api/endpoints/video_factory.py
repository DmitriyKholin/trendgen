"""
AI-Фабрика faceless-видео — эндпоинты (Фаза 8.2).
Стиль: brands.py (_ensure_workspace_access, get_db, get_current_user).
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.workspace import WorkspaceMember
from app.crud import crud_video_render_job as crud_job
from app.schemas.video_render_job import (
    VideoRenderJobCreate,
    VideoRenderJobResponse,
    VideoRenderJobUpdate,
    VideoFormatInfo,
    VideoStyleInfo,
    BatchRenderRequest,
    BatchRenderResult,
)
from app.services.video import formats as fmt_mod
from app.services.video import styles as style_mod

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


# ============ СПРАВОЧНИКИ (витрина для UI) ============

@router.get("/formats", response_model=list[VideoFormatInfo])
async def get_formats(current_user=Depends(get_current_user)):
    """Список форматов роликов (facts/top/quotes/...)."""
    return fmt_mod.list_format_infos(only_available=True)


@router.get("/styles", response_model=list[VideoStyleInfo])
async def get_styles(current_user=Depends(get_current_user)):
    """Список стилей оформления (cinema/news/neon/minimal/meme)."""
    infos = []
    for key, preset in style_mod.STYLE_PRESETS.items():
        infos.append(VideoStyleInfo(
            key=key,
            label=getattr(preset, "label", key.capitalize()),
            description=getattr(preset, "description", None),
        ))
    return infos


@router.get("/voices")
async def get_voices(current_user=Depends(get_current_user)):
    """Доступные голоса TTS (ru)."""
    return [
        {"key": fmt_mod.VOICE_SVETLANA, "label": "Светлана (жен.)"},
        {"key": fmt_mod.VOICE_DMITRY, "label": "Дмитрий (муж.)"},
    ]


@router.get("/music")
async def get_music(current_user=Depends(get_current_user)):
    """Доступные музыкальные настроения."""
    return [
        {"key": "calm", "label": "Спокойная"},
        {"key": "energetic", "label": "Энергичная"},
        {"key": "dramatic", "label": "Драматичная"},
        {"key": "none", "label": "Без музыки"},
    ]


# ============ ОСНОВНОЙ ПОТОК ============

@router.post("/script", response_model=VideoRenderJobResponse,
             status_code=status.HTTP_201_CREATED)
async def preview_script(
    payload: VideoRenderJobCreate,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Превью сценария: создаёт джобу (queued) + генерит scenes БЕЗ рендера.

    Флоу: POST /script -> PATCH /jobs/{id}/scenes (правка) -> POST /render {job_id}.
    """
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    if not payload.topic:
        raise HTTPException(status_code=422, detail="Нужна тема (topic)")
    if not payload.format:
        raise HTTPException(status_code=422, detail="Нужен format")

    # 1) создаём джобу-черновик (queued, но БЕЗ .kiq — рендер не стартует)
    job = await crud_job.create_render_job(
        db,
        workspace_id=workspace_id,
        format=payload.format,
        style=payload.style,
        topic=payload.topic,
        voice=payload.voice,
        music_on=payload.music_on,
        source_ref=payload.source_ref or "manual",
        generated_script_id=payload.generated_script_id,
        created_by_user_id=current_user.id,
    )

    # 2) генерим сценарий -> scenes
    from app.services.video.script_gen import generate_faceless_script
    try:
        result = await generate_faceless_script(
            db,
            workspace_id=workspace_id,
            topic=payload.topic,
            format_key=payload.format,
        )
    except Exception as e:
        # fail-soft: джоба остаётся, но помечаем ошибку генерации
        await crud_job.update_job_status(
            db, job.id, status="failed",
            error_message=f"script_gen: {e}")
        raise HTTPException(
            status_code=502,
            detail=f"Не удалось сгенерировать сценарий: {e}")

    # 3) пишем scenes в джобу (через существующий crud — не трогаем модель)
    job = await crud_job.update_job_status(
        db, job.id, scenes=result.scenes)

    return job


@router.patch("/jobs/{job_id}/scenes", response_model=VideoRenderJobResponse)
async def update_scenes(
    job_id: int,
    payload: VideoRenderJobUpdate,
    workspace_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Правка сцен ДО старта рендера. Разрешено только пока status==queued."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    job = await crud_job.get_render_job(db, job_id, workspace_id=workspace_id)
    if not job:
        raise HTTPException(status_code=404, detail="Джоба не найдена")

    # защита от гонки: нельзя править уже рендерящуюся/готовую джобу
    if job.status != "queued":
        raise HTTPException(
            status_code=409,
            detail=f"Правка недоступна: джоба в статусе '{job.status}' "
                   f"(можно только 'queued')")

    if payload.scenes is None:
        raise HTTPException(status_code=422, detail="Нужно поле scenes")

    # SceneItem -> dict для JSON-колонки
    scenes_data = [sc.model_dump() for sc in payload.scenes]
    job = await crud_job.update_job_status(db, job_id, scenes=scenes_data)
    return job


@router.post("/render", response_model=VideoRenderJobResponse,
             status_code=status.HTTP_202_ACCEPTED)
async def create_render(
    payload: VideoRenderJobCreate,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Запустить рендер (taskiq).

    Два режима:
      • payload.job_id задан -> запустить УЖЕ созданную джобу (из /script);
      • иначе -> создать новую по topic и запустить.
    """
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    # --- режим 1: запуск существующей джобы (после /script + PATCH) ---
    if payload.job_id is not None:
        job = await crud_job.get_render_job(
            db, payload.job_id, workspace_id=workspace_id)
        if not job:
            raise HTTPException(status_code=404, detail="Джоба не найдена")
        if job.status != "queued":
            raise HTTPException(
                status_code=409,
                detail=f"Джоба уже '{job.status}' — повторный запуск недоступен")
        from app.core.worker import render_video_task
        await render_video_task.kiq(job.id)
        return job

    # --- режим 2: создать новую по topic и запустить ---
    if not payload.topic and not payload.generated_script_id:
        raise HTTPException(
            status_code=422,
            detail="Нужна тема (topic), generated_script_id или job_id")
    if not payload.format:
        raise HTTPException(status_code=422, detail="Нужен format")

    job = await crud_job.create_render_job(
        db,
        workspace_id=workspace_id,
        format=payload.format,
        style=payload.style,
        topic=payload.topic,
        voice=payload.voice,
        music_on=payload.music_on,
        source_ref=payload.source_ref or "manual",
        generated_script_id=payload.generated_script_id,
        created_by_user_id=current_user.id,
    )

    from app.core.worker import render_video_task
    await render_video_task.kiq(job.id)
    return job


@router.get("/jobs", response_model=list[VideoRenderJobResponse])
async def list_jobs(
    workspace_id: int = Query(...),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Список джоб воркспейса (для истории/дашборда)."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await crud_job.list_render_jobs(
        db, workspace_id, status=status_filter, limit=limit, offset=offset)


@router.get("/jobs/{job_id}", response_model=VideoRenderJobResponse)
async def get_job(
    job_id: int,
    workspace_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Статус/прогресс джобы (поллинг из UI)."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    job = await crud_job.get_render_job(db, job_id, workspace_id=workspace_id)
    if not job:
        raise HTTPException(status_code=404, detail="Джоба не найдена")
    return job


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: int,
    workspace_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Удалить джобу."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    ok = await crud_job.delete_render_job(db, job_id, workspace_id=workspace_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Джоба не найдена")
    return None


# ============ КАРКАСЫ (Фаза 1 / 6.4 наполнят) ============

@router.get("/topics")
async def get_topics(
    source_id: int = Query(...),
    current_user=Depends(get_current_user),
):
    """Темы из источника (Режим B). Наполняется в Фазе 1."""
    raise HTTPException(status_code=501, detail="Режим B — в разработке (Фаза 1)")


@router.post("/render/from-trend/{trend_id}")
async def render_from_trend(
    trend_id: int,
    current_user=Depends(get_current_user),
):
    """Мост тренд→фабрика (Режим C). Наполняется в Фазе 1."""
    raise HTTPException(status_code=501, detail="Режим C — в разработке (Фаза 1)")


@router.post("/render/batch", response_model=BatchRenderResult,
             status_code=status.HTTP_202_ACCEPTED)
async def render_batch(
    payload: BatchRenderRequest,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Пакет N роликов (best-effort). Item: job_id (готовая) или topic (новая).

    N вызовов .kiq = очередь из N (taskiq распараллелит по воркерам).
    """
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    from app.core.worker import render_video_task

    queued: list[int] = []
    failed: list[dict] = []

    for idx, item in enumerate(payload.items):
        try:
            # режим 1: готовая джоба (из /script)
            if item.job_id is not None:
                job = await crud_job.get_render_job(
                    db, item.job_id, workspace_id=workspace_id)
                if not job:
                    raise ValueError(f"джоба {item.job_id} не найдена")
                if job.status != "queued":
                    raise ValueError(f"джоба {item.job_id} уже '{job.status}'")
            # режим 2: новая по теме
            else:
                if not item.topic:
                    raise ValueError("нужен topic или job_id")
                if not item.format:
                    raise ValueError("нужен format")
                job = await crud_job.create_render_job(
                    db,
                    workspace_id=workspace_id,
                    format=item.format,
                    style=item.style,
                    topic=item.topic,
                    voice=item.voice,
                    music_on=item.music_on,
                    source_ref="batch",
                    created_by_user_id=current_user.id,
                )
            await render_video_task.kiq(job.id)
            queued.append(job.id)
        except Exception as e:
            failed.append({"index": idx,
                           "topic": item.topic,
                           "job_id": item.job_id,
                           "error": str(e)})

    return BatchRenderResult(
        queued=queued, failed=failed,
        total=len(payload.items), queued_count=len(queued))
