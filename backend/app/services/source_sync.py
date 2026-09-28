"""Универсальная синхронизация Source -> TrendItem.

Берёт провайдер по source, тянет fetch_items(), дедупит по url:
  - нет в БД  -> создаём TrendItem (source_id, thumbnail_url, метрики)
  - есть      -> обновляем метрики

После сохранения:
  1) пересчитываем CreatorStats (baseline автора) для затронутых авторов;
  2) финально считаем trend_score (шаг 3.3) с учётом свежего baseline и бренда,
     сохраняем score + score_breakdown.

Падение пересчёта скоров НЕ рушит синк — ролики уже сохранены.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import quota
from app.services.quota import QuotaError
from app.models.trend_item import TrendItem
from app.models.brand import BrandProfile
from app.models.creator_stats import CreatorStats
from app.services.providers.factory import get_provider_for_source
from app.services.analysis.creator_baseline import recalc_for_authors
from app.services.analysis.scoring import compute_trend_score

logger = logging.getLogger(__name__)


def _platform_of(source) -> str:
    st = source.source_type or ""
    if st.startswith("youtube"):
        return "youtube"
    if st.startswith("instagram"):
        return "instagram"
    if st.startswith("telegram"):
        return "telegram"
    if st.startswith("tiktok"):
        return "tiktok"
    return st.split("_")[0] if "_" in st else st


async def _load_brand(db: AsyncSession, workspace_id: int) -> BrandProfile | None:
    res = await db.execute(
        select(BrandProfile)
        .where(BrandProfile.workspace_id == workspace_id)
        .order_by(BrandProfile.id.asc())
        .limit(1)
    )
    return res.scalar_one_or_none()


async def _rescore_touched(
    db: AsyncSession,
    workspace_id: int,
    platform: str,
    touched_ids: list[int],
) -> None:
    """Финальный пересчёт trend_score + breakdown для затронутых трендов.

    Вызывается ПОСЛЕ recalc_for_authors, чтобы creator_outlier учитывал
    свежий baseline. Отказоустойчив: ошибки логируются, синк не рушится.
    """
    if not touched_ids:
        return

    brand = await _load_brand(db, workspace_id)

    # baseline авторов одним запросом
    stats_res = await db.execute(
        select(CreatorStats).where(
            CreatorStats.workspace_id == workspace_id,
            CreatorStats.platform == platform,
        )
    )
    stats_by_author = {s.author_username: s for s in stats_res.scalars().all()}

    items_res = await db.execute(
        select(TrendItem).where(TrendItem.id.in_(touched_ids))
    )
    for trend in items_res.scalars().all():
        stats = stats_by_author.get(trend.author_username)
        result = compute_trend_score(trend, creator_stats=stats, brand=brand)
        trend.trend_score = result.total
        trend.score_breakdown = result.breakdown
        db.add(trend)

    await db.commit()


class _M:
    """Обёртка метрик (совместимость на случай будущего использования)."""
    def __init__(self, views, likes, comments, shares, saves):
        self.views = views or 0
        self.likes = likes or 0
        self.comments = comments or 0
        self.shares = shares or 0
        self.saves = saves or 0


async def sync_source(db: AsyncSession, source, *, limit: int = 20) -> dict:
    """Синхронизирует один источник. Возвращает {created, updated, total}."""
    query = source.query or source.url
    if not query:
        raise ValueError("У источника не задан query/url")

    is_youtube = source.source_type in ("youtube_search", "youtube_channel")
    if is_youtube:
        await quota.check(source.workspace_id, source.source_type)

    provider = get_provider_for_source(source)
    platform = _platform_of(source)

    created = 0
    updated = 0
    affected_authors: set[str] = set()
    touched_ids: list[int] = []

    try:
        items = await provider.fetch_items(query, limit=limit)

        for item in items:
            if not getattr(item, "url", None):
                continue

            m = item.metrics
            metrics = _M(m.views, m.likes, m.comments, m.shares, m.saves)

            res = await db.execute(
                select(TrendItem).where(TrendItem.url == item.url)
            )
            trend = res.scalar_one_or_none()

            if trend is None:
                author = item.author_username or "Unknown"
                trend = TrendItem(
                    workspace_id=source.workspace_id,
                    platform=platform,
                    source_type=source.source_type,
                    url=item.url,
                    author_username=author,
                    caption=item.caption or item.description or "",
                    published_at=item.published_at,
                    views=metrics.views,
                    likes=metrics.likes,
                    comments=metrics.comments,
                    shares=metrics.shares,
                    saves=metrics.saves,
                    source_id=source.id,
                    thumbnail_url=item.thumbnail_url,
                    trend_score=0.0,  # финально посчитаем после baseline
                    status="new",
                )
                db.add(trend)
                created += 1
                affected_authors.add(author)
            else:
                trend.views = metrics.views
                trend.likes = metrics.likes
                trend.comments = metrics.comments
                trend.shares = metrics.shares
                trend.saves = metrics.saves
                if item.thumbnail_url and not trend.thumbnail_url:
                    trend.thumbnail_url = item.thumbnail_url
                if trend.source_id is None:
                    trend.source_id = source.id
                db.add(trend)
                updated += 1
                if trend.author_username:
                    affected_authors.add(trend.author_username)

        source.status = "active"
        source.last_error = None
        source.last_checked_at = datetime.now(timezone.utc)

        manual_notice = getattr(provider, "manual_notice", None)
        if manual_notice and not items:
            source.last_error = manual_notice

        db.add(source)

        await db.commit()

        # id-шники затронутых трендов (после commit они точно есть)
        if affected_authors:
            urls = [it.url for it in items if getattr(it, "url", None)]
            if urls:
                touched_res = await db.execute(
                    select(TrendItem.id).where(
                        TrendItem.workspace_id == source.workspace_id,
                        TrendItem.url.in_(urls),
                    )
                )
                touched_ids = [row[0] for row in touched_res.all()]

        if is_youtube:
            await quota.commit(source.workspace_id, source.source_type)

        # --- пересчёт baseline + финальный скоринг (не критично для синка) ---
        if affected_authors:
            try:
                await recalc_for_authors(
                    db, source.workspace_id, platform, affected_authors, commit=True
                )
                await _rescore_touched(
                    db, source.workspace_id, platform, touched_ids
                )
            except Exception:
                logger.exception(
                    "baseline/scoring recalc failed for source_id=%s platform=%s",
                    source.id, platform,
                )
                await db.rollback()

        return {"created": created, "updated": updated, "total": created + updated}

    except Exception as e:
        await db.rollback()
        source.status = "error"
        source.last_error = str(e)[:500]
        source.last_checked_at = datetime.now(timezone.utc)
        db.add(source)
        await db.commit()
        raise
