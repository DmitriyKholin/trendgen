from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.trend_item import TrendItem
from app.models.workspace import WorkspaceMember
from app.models.generated_script import GeneratedScript
from app.schemas.generated_script import (
    GeneratedScriptResponse,
    GeneratedScriptUpdate,
    GenerateScriptsRequest,
    GenerateScriptsResponse,
    PublishScriptRequest,
    ScriptPerformanceResponse,
    ScriptMediaMetrics,
    ScriptVsBenchmark,
)
from app.schemas.instagram import InstagramMediaResponse
from app.crud.crud_generated_script import (
    get_generated_script,
    get_generated_script_with_media,
    list_generated_scripts_by_trend,
    update_generated_script,
    delete_generated_script,
    set_script_status,
    link_script_to_media,
    unlink_script_from_media,
)
from app.crud import crud_instagram_media
from app.services.scripts import generate_scripts_for_trend

router = APIRouter()

async def _get_trend_or_404(db: AsyncSession, trend_id: int) -> TrendItem:
    result = await db.execute(select(TrendItem).where(TrendItem.id == trend_id))
    trend = result.scalar_one_or_none()
    if not trend:
        raise HTTPException(status_code=404, detail="Тренд не найден")
    return trend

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

async def _get_script_or_404(db: AsyncSession, script_id: int) -> GeneratedScript:
    script = await get_generated_script(db, script_id)
    if not script:
        raise HTTPException(status_code=404, detail="Сценарий не найден")
    return script

def _engagement_rate(media) -> float | None:
    if not media or not media.plays or media.plays <= 0:
        return None
    interactions = media.total_interactions
    if interactions is None:
        interactions = (
            (media.like_count or 0)
            + (media.comments_count or 0)
            + (media.saves or 0)
            + (media.shares or 0)
        )
    try:
        return round(float(interactions) * 100.0 / float(media.plays), 2)
    except Exception:
        return None

def _ratio(value: float | int | None, avg: float | None) -> float | None:
    if value is None or avg is None or avg == 0:
        return None
    try:
        return round(float(value) / float(avg), 3)
    except Exception:
        return None

@router.post(
    "/{trend_id}/scripts/generate",
    response_model=GenerateScriptsResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_scripts(
    trend_id: int,
    body: GenerateScriptsRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    trend = await _get_trend_or_404(db, trend_id)
    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    # Защита: Убеждаемся, что фронт точно прислал ID выбранной идеи
    if not body.adaptation_idea_id:
        raise HTTPException(status_code=400, detail="Необходимо выбрать идею адаптации (adaptation_id)")

    # Добавляем приказ для нейросети генерировать нужный тип
    base_extra = body.extra_instructions or ""
    if body.script_type == "ai":
        type_hint = "ДЛЯ AI-ГЕНЕРАЦИИ (нейросети). ОБЯЗАТЕЛЬНО заполни поля camera_movement, optics_equipment и lighting."
    elif body.script_type == "cartoon":
        type_hint = "ДЛЯ АНИМАЦИИ (2D/3D). Акцент на визуал персонажей и динамичную раскадровку."
    else:
        type_hint = "ДЛЯ ЖИВОЙ СЪЕМКИ (блогер/обзорщик). Акцент на подачу, харизму и советы по ракурсу."

    injected_extra = (
        f"{base_extra}\n\n"
        f"[ВАЖНОЕ СИСТЕМНОЕ ТРЕБОВАНИЕ]: Сгенерируй ровно {body.count} сценариев. "
        f"ВСЕ сценарии в массиве должны иметь script_type = '{body.script_type}'. "
        f"Они должны быть предназначены строго {type_hint}"
    )

    try:
        scripts = await generate_scripts_for_trend(
            db,
            trend_item_id=trend_id,
            brand_profile_id=body.brand_profile_id,
            viral_analysis_id=body.viral_analysis_id,
            adaptation_idea_id=body.adaptation_idea_id, # Обязательно передаем идею!
            count=body.count,
            platform=body.platform,
            target_duration=body.target_duration, # Передаем длительность!
            goal=body.goal,
            language=body.language,
            extra_instructions=injected_extra, 
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Ошибка генерации сценариев: {e}",
        )

    return GenerateScriptsResponse(
        trend_item_id=trend_id,
        count=len(scripts),
        scripts=scripts,
        message=f"Сгенерировано сценариев: {len(scripts)}",
    )

@router.get("/{trend_id}/scripts", response_model=list[GeneratedScriptResponse])
async def list_scripts_for_trend(
    trend_id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    trend = await _get_trend_or_404(db, trend_id)
    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)
    return await list_generated_scripts_by_trend(db, trend_id)

@router.get("/scripts/{script_id}", response_model=GeneratedScriptResponse)
async def get_script(
    script_id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    script = await _get_script_or_404(db, script_id)
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)
    return script

@router.patch("/scripts/{script_id}", response_model=GeneratedScriptResponse)
async def patch_script(
    script_id: int, body: GeneratedScriptUpdate, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    script = await _get_script_or_404(db, script_id)
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)
    return await update_generated_script(db, script, body)

@router.post("/scripts/{script_id}/select", response_model=GeneratedScriptResponse)
async def select_script(
    script_id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    script = await _get_script_or_404(db, script_id)
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)
    return await set_script_status(db, script, "ready")

@router.post("/scripts/{script_id}/publish", response_model=GeneratedScriptResponse)
async def publish_script(
    script_id: int, body: PublishScriptRequest, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    script = await _get_script_or_404(db, script_id)
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)
    media = None
    if body.instagram_media_id is not None:
        media = await crud_instagram_media.get_by_id(db, body.instagram_media_id)
    elif body.ig_media_id and body.instagram_account_id:
        media = await crud_instagram_media.get_by_account_and_ig_media(
            db, instagram_account_id=body.instagram_account_id, ig_media_id=body.ig_media_id,
        )
    if not media:
        raise HTTPException(status_code=404, detail="Instagram media не найден. Сначала sync аккаунта.")
    if media.workspace_id != script.workspace_id:
        raise HTTPException(status_code=400, detail="Media и сценарий из разных воркспейсов")
    return await link_script_to_media(db, script, media, status="published")

@router.get("/scripts/{script_id}/performance", response_model=ScriptPerformanceResponse)
async def script_performance(
    script_id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    script = await get_generated_script_with_media(db, script_id)
    if not script:
        raise HTTPException(status_code=404, detail="Сценарий не найден")
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)
    media = script.instagram_media
    if not media:
        return ScriptPerformanceResponse(
            script=script, media=None, metrics=None, vs_benchmark=None,
            message="Сценарий ещё не привязан к Instagram media. Вызови POST /trends/scripts/{id}/publish"
        )
    eng = _engagement_rate(media)
    metrics = ScriptMediaMetrics(
        plays=media.plays, reach=media.reach, like_count=media.like_count, comments_count=media.comments_count,
        saves=media.saves, shares=media.shares, total_interactions=media.total_interactions,
        avg_watch_time=media.avg_watch_time, engagement_rate=eng,
    )
    bench = await crud_instagram_media.calculate_benchmarks(
        db, workspace_id=script.workspace_id, instagram_account_id=media.instagram_account_id,
        product_type=media.product_type or "REELS", days=None,
    )
    plays_ratio = _ratio(media.plays, bench.get("avg_views"))
    eng_ratio = _ratio(eng, bench.get("avg_engagement_rate"))
    is_above = (plays_ratio >= 1.0) if plays_ratio is not None else None
    vs = ScriptVsBenchmark(
        plays_ratio=plays_ratio, engagement_ratio=eng_ratio, saves_ratio=_ratio(media.saves, bench.get("avg_saves")),
        comments_ratio=_ratio(media.comments_count, bench.get("avg_comments")), is_above_average=is_above,
    )
    return ScriptPerformanceResponse(
        script=script, media=InstagramMediaResponse.model_validate(media), metrics=metrics, vs_benchmark=vs, message="ok"
    )

@router.delete("/scripts/{script_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_script(
    script_id: int, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)
):
    script = await _get_script_or_404(db, script_id)
    await _ensure_workspace_access(db, script.workspace_id, current_user.id)
    await delete_generated_script(db, script)
    return None