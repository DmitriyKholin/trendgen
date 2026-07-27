from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.database import get_db
from app.api.auth import get_current_user
from app.models.trend_item import TrendItem
from app.models.workspace import WorkspaceMember
from app.models.viral_analysis import ViralAnalysis
from app.schemas.viral_analysis import (
    ViralAnalysisResponse,
    ViralAnalysisEnqueueResponse,
)
from app.services.analysis.viral import enqueue_viral_analysis
from app.core.worker import analyze_trend_task

router = APIRouter()


async def _get_trend_or_404(db: AsyncSession, trend_id: int) -> TrendItem:
    result = await db.execute(select(TrendItem).where(TrendItem.id == trend_id))
    trend = result.scalar_one_or_none()
    if not trend:
        raise HTTPException(status_code=404, detail="Тренд не найден")
    return trend


async def _ensure_workspace_access(db: AsyncSession, workspace_id: int, user_id: int) -> None:
    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к воркспейсу")


@router.post(
    "/{trend_id}/analyze",
    response_model=ViralAnalysisEnqueueResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_trend(
    trend_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    trend = await _get_trend_or_404(db, trend_id)
    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    try:
        analysis = await enqueue_viral_analysis(db, trend_item_id=trend_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        await analyze_trend_task.kiq(analysis.id)
    except Exception as e:
        analysis.status = "failed"
        analysis.error_message = f"Не удалось поставить задачу в очередь: {e}"
        await db.commit()
        raise HTTPException(
            status_code=503,
            detail=f"Очередь недоступна (Redis/worker). Детали: {e}",
        )

    return ViralAnalysisEnqueueResponse(
        analysis_id=analysis.id,
        trend_item_id=trend_id,
        status=analysis.status,
        message="Анализ поставлен в очередь",
    )


@router.get(
    "/{trend_id}/analysis",
    response_model=ViralAnalysisResponse,
)
async def get_latest_analysis(
    trend_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    trend = await _get_trend_or_404(db, trend_id)
    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    result = await db.execute(
        select(ViralAnalysis)
        .where(ViralAnalysis.trend_item_id == trend_id)
        .order_by(ViralAnalysis.id.desc())
        .limit(1)
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Анализ ещё не запускался")
    return analysis


@router.get(
    "/{trend_id}/analysis/{analysis_id}",
    response_model=ViralAnalysisResponse,
)
async def get_analysis_by_id(
    trend_id: int,
    analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    trend = await _get_trend_or_404(db, trend_id)
    await _ensure_workspace_access(db, trend.workspace_id, current_user.id)

    result = await db.execute(
        select(ViralAnalysis).where(
            ViralAnalysis.id == analysis_id,
            ViralAnalysis.trend_item_id == trend_id,
        )
    )
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Анализ не найден")
    return analysis
