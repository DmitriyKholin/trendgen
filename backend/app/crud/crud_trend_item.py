import math
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func, and_, exists, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.trend_item import TrendItem
from app.models.transcript import Transcript
from app.models.viral_analysis import ViralAnalysis
from app.models.generated_script import GeneratedScript
from app.schemas.trend_item import TrendItemCreate


def calculate_trend_score(metrics, published_at: datetime | None) -> float:
    """
    Рассчитывает trend_score v1.1 на основе сырых метрик.
    Возвращает значение от 0.0 до 100.0.
    """
    if not metrics:
        # Если метрик нет вообще, даем базовый "авансовый" балл (10.0), а не 0
        return 10.0

    # Pydantic модели можно читать через getattr, а dict через .get()
    # Сделаем универсально
    views = getattr(metrics, "views", 0) or 0
    likes = getattr(metrics, "likes", 0) or 0
    comments = getattr(metrics, "comments", 0) or 0
    shares = getattr(metrics, "shares", 0) or 0
    saves = getattr(metrics, "saves", 0) or 0

    # 1. views_score (0-100). 
    # Смягчили шкалу. 100 просмотров ~20 баллов, 10к ~50, 1М ~75, 100М ~100
    if views > 0:
        views_score = min(math.log10(max(views, 1)) * 12.5, 100.0)
    else:
        views_score = 0.0

    # 2. engagement_score (0-100).
    total_engagements = likes + comments + shares + saves
    er = (total_engagements / views * 100) if views > 0 else 0.0
    # Нормальный ER для Reels/Shorts это 1-5%. Умножим на 10, чтобы 10% ER давал 100 баллов.
    engagement_score = min(er * 10, 100.0)

    # 3. recency_score (0-100). Свежесть ролика.
    if published_at:
        now = datetime.now(timezone.utc)
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)

        days_old = max((now - published_at).days, 0)
        # Убывает за 30 дней в 0
        recency_score = max(100.0 - (days_old * 3.3), 0.0)
    else:
        # Если дату не смогли спарсить, даем 70 баллов "авансом" за свежесть
        recency_score = 70.0

    # 4. relevance_score (0-100). Пока заглушка
    relevance_score = 50.0

    # Итоговая формула
    trend_score = (
        views_score * 0.40
        + engagement_score * 0.35
        + recency_score * 0.15
        + relevance_score * 0.10
    )

    return round(trend_score, 1)


async def recalculate_and_save_score(db: AsyncSession, trend: TrendItem) -> TrendItem:
    """
    Вспомогательная функция. Вызывать её из воркеров, когда обновились просмотры и лайки.
    """
    class DummyMetrics:
        views = trend.views
        likes = trend.likes
        comments = trend.comments
        shares = trend.shares
        saves = trend.saves
        
    trend.trend_score = calculate_trend_score(DummyMetrics(), trend.published_at)
    db.add(trend)
    await db.commit()
    await db.refresh(trend)
    return trend


async def create_trend_item(db: AsyncSession, obj_in: TrendItemCreate) -> TrendItem:
    # Вычисляем trend_score перед сохранением
    trend_score = calculate_trend_score(obj_in.metrics, obj_in.published_at)

    # Создаем объект базы данных
    db_obj = TrendItem(
        workspace_id=obj_in.workspace_id,
        platform=obj_in.platform,
        source_type="manual",  # Жестко задаем, так как добавляем вручную
        url=obj_in.url,
        author_username=obj_in.author,
        caption=obj_in.caption,
        published_at=obj_in.published_at,
        trend_score=trend_score,
        status="new",
    )

    # Если передали метрики, заполняем их
    if obj_in.metrics:
        db_obj.views = obj_in.metrics.views
        db_obj.likes = obj_in.metrics.likes
        db_obj.comments = obj_in.metrics.comments
        db_obj.shares = obj_in.metrics.shares
        db_obj.saves = obj_in.metrics.saves
        db_obj.author_followers_count = obj_in.metrics.author_followers_count

    # Сохраняем в базу
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)

    return db_obj


async def get_trend_item(db: AsyncSession, trend_id: int) -> Optional[TrendItem]:
    result = await db.execute(select(TrendItem).where(TrendItem.id == trend_id))
    return result.scalar_one_or_none()


async def update_trend_status(
    db: AsyncSession,
    trend: TrendItem,
    status: str,
) -> TrendItem:
    trend.status = status
    db.add(trend)
    await db.commit()
    await db.refresh(trend)
    return trend


# Замени функцию list_trend_items в файле app/crud/crud_trend_item.py на эту:

async def list_trend_items(
    db: AsyncSession,
    *,
    workspace_id: int,
    platform: Optional[str] = None,
    topic: Optional[str] = None,
    status: Optional[str] = None,
    source_type: Optional[str] = None,
    exclude_source_type: Optional[str] = None,
    auto_selected: Optional[bool] = None,
    score_min: Optional[float] = None,
    score_max: Optional[float] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[TrendItem], int]:
    """
    Список трендов воркспейса с фильтрами.
    Возвращает (items, total).
    """
    filters = [TrendItem.workspace_id == workspace_id]

    if platform:
        filters.append(TrendItem.platform == platform.lower())

    if status:
        filters.append(TrendItem.status == status)

    if source_type:
        filters.append(TrendItem.source_type == source_type)

    if exclude_source_type:
        filters.append(TrendItem.source_type != exclude_source_type)

    if auto_selected is not None:
        filters.append(TrendItem.auto_selected.is_(auto_selected))

    if score_min is not None:
        filters.append(TrendItem.trend_score >= score_min)

    if score_max is not None:
        filters.append(TrendItem.trend_score <= score_max)

    if date_from is not None:
        filters.append(TrendItem.published_at >= date_from)

    if date_to is not None:
        filters.append(TrendItem.published_at <= date_to)

    if topic:
        topic_q = f"%{topic.strip()}%"
        filters.append(
            exists(
                select(ViralAnalysis.id).where(
                    ViralAnalysis.trend_item_id == TrendItem.id,
                    ViralAnalysis.status == "completed",
                    ViralAnalysis.topic.ilike(topic_q),
                )
            )
        )

    count_q = select(func.count()).select_from(TrendItem).where(and_(*filters))
    total = int((await db.execute(count_q)).scalar_one())

    sort_map = {
        "created_at": TrendItem.created_at,
        "published_at": TrendItem.published_at,
        "trend_score": TrendItem.trend_score,
        "views": TrendItem.views,
        "likes": TrendItem.likes,
        "status": TrendItem.status,
    }
    sort_col = sort_map.get(sort_by, TrendItem.created_at)
    
    # ИСПРАВЛЕНИЕ СОРТИРОВКИ: 
    # Заставляем БД помещать NULL-значения в самый конец, чтобы они не засоряли выдачу 
    # при сортировке "по убыванию"
    if sort_order.lower() == "asc":
        order_expr = sort_col.asc().nulls_last()
    else:
        order_expr = sort_col.desc().nulls_last()

    q = (
        select(TrendItem)
        .where(and_(*filters))
        .options(
            selectinload(TrendItem.transcripts),
            selectinload(TrendItem.viral_analyses),
            selectinload(TrendItem.generated_scripts),
            selectinload(TrendItem.media_assets),
        )
        .order_by(order_expr)
        .limit(min(max(limit, 1), 200))
        .offset(max(offset, 0))
    )
    result = await db.execute(q)
    items = list(result.scalars().all())
    return items, total


def trend_to_list_item(trend: TrendItem, creator_baseline: float | None = None) -> dict:
    """Собрать dict для TrendItemListItem из ORM + relations.

    creator_baseline — avg_views автора (CreatorStats). Если задан и > 0 —
    считаем множитель views/baseline. Если None — поля остаются None.
    """
    transcripts = trend.transcripts or []
    analyses = trend.viral_analyses or []
    scripts = trend.generated_scripts or []

    has_transcript = any(t.status == "completed" and t.text for t in transcripts)
    completed_analyses = [a for a in analyses if a.status == "completed"]
    has_analysis = len(completed_analyses) > 0
    has_scripts = len(scripts) > 0

    hook = None
    topic = None
    if completed_analyses:
        latest = sorted(completed_analyses, key=lambda a: a.id, reverse=True)[0]
        hook = latest.hook
        topic = latest.topic

    views = trend.views or 0
    multiplier = None
    if creator_baseline and creator_baseline > 0 and views > 0:
        multiplier = round(views / creator_baseline, 1)

    return {
        "id": trend.id,
        "workspace_id": trend.workspace_id,
        "platform": trend.platform,
        "source_type": trend.source_type,
        "auto_selected": trend.auto_selected,
        "auto_pipeline_status": trend.auto_pipeline_status,
        "url": trend.url,
        "author_username": trend.author_username,
        "views": views,
        "likes": trend.likes or 0,
        "comments": trend.comments or 0,
        "published_at": trend.published_at,
        "created_at": trend.created_at,
        "trend_score": trend.trend_score or 0.0,
        "trend_score_breakdown": trend.score_breakdown,
        "status": trend.status,
        "hook": hook,
        "topic": topic,
        "has_transcript": has_transcript,
        "has_analysis": has_analysis,
        "has_scripts": has_scripts,
        "creator_avg_views": creator_baseline,
        "views_vs_creator_baseline": multiplier,
    }

async def list_trend_items_by_source(
    db: AsyncSession,
    *,
    source_id: int,
    sort_by: str = "published_at",
    sort_order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[TrendItem], int]:
    """Ролики, подтянутые из конкретного источника (для карточек источников)."""
    filters = [TrendItem.source_id == source_id]

    count_q = select(func.count()).select_from(TrendItem).where(and_(*filters))
    total = int((await db.execute(count_q)).scalar_one())

    sort_map = {
        "created_at": TrendItem.created_at,
        "published_at": TrendItem.published_at,
        "trend_score": TrendItem.trend_score,
        "views": TrendItem.views,
        "likes": TrendItem.likes,
    }
    sort_col = sort_map.get(sort_by, TrendItem.published_at)

    if sort_order.lower() == "asc":
        order_expr = sort_col.asc().nulls_last()
    else:
        order_expr = sort_col.desc().nulls_last()

    q = (
        select(TrendItem)
        .where(and_(*filters))
        .order_by(order_expr)
        .limit(min(max(limit, 1), 200))
        .offset(max(offset, 0))
    )
    result = await db.execute(q)
    items = list(result.scalars().all())
    return items, total
