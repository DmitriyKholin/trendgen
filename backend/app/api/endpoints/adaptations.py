from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.db.database import get_db
from app.api.auth import get_current_user
from app.crud.crud_adaptation import get_adaptations_by_trend, get_adaptation_by_id, delete_adaptation
from app.schemas.adaptation import GenerateAdaptationsRequest, AdaptationIdeaResponse
from app.models.trend_item import TrendItem
from app.models.viral_analysis import ViralAnalysis
from sqlalchemy.future import select

from app.services.scripts.adaptation import generate_adaptations_for_trend

router = APIRouter()

@router.get("/trends/{trend_id}/adaptations", response_model=List[AdaptationIdeaResponse])
async def list_adaptations(
    trend_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Получить все идеи адаптации для конкретного тренда"""
    ideas = await get_adaptations_by_trend(db, trend_id)
    return ideas

@router.post("/trends/{trend_id}/adaptations/generate", response_model=List[AdaptationIdeaResponse])
async def generate_adaptations(
    trend_id: int,
    req: GenerateAdaptationsRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Сгенерировать 3 идеи адаптации через AI"""
    # 1. Проверяем тренд
    trend = await db.execute(select(TrendItem).where(TrendItem.id == trend_id))
    trend_obj = trend.scalar_one_or_none()
    if not trend_obj:
        raise HTTPException(status_code=404, detail="Тренд не найден")

    # 2. Проверяем анализ
    analysis = await db.execute(select(ViralAnalysis).where(ViralAnalysis.id == req.viral_analysis_id))
    analysis_obj = analysis.scalar_one_or_none()
    if not analysis_obj or analysis_obj.status != "completed":
        raise HTTPException(status_code=400, detail="Нужен завершенный виральный анализ")

    # 3. Генерируем идеи
    try:
        ideas = await generate_adaptations_for_trend(
            db=db,
            trend=trend_obj,
            analysis=analysis_obj,
            req=req,
            workspace_id=trend_obj.workspace_id
        )
        return ideas
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/trends/{trend_id}/adaptations/{idea_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_adaptation_endpoint(
    trend_id: int,
    idea_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    idea = await get_adaptation_by_id(db, idea_id)
    if idea is None or idea.trend_item_id != trend_id:
        raise HTTPException(status_code=404, detail="Adaptation idea not found")
    await delete_adaptation(db, idea)
    await db.commit()
    return None
