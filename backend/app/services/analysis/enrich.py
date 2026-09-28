"""
Пересчёт trend_score и baseline автора по УЖЕ СОХРАНЁННЫМ метрикам TrendItem.

⚠️ ВАЖНО (после фикса лимитов RapidAPI):
    Метрики (views/likes/comments/подписчики) НЕ забираются здесь из RapidAPI.
    Источник метрик — RSS и официальные API (Meta Graph API, YouTube Data API),
    которые складывают их в TrendItem через services/source_sync.py и провайдеры.
    RapidAPI в проекте используется ИСКЛЮЧИТЕЛЬНО для скачивания видео-файла.

Точка входа: enrich_trend_item(db, item, commit=False)
Функция берёт метрики, которые УЖЕ лежат в item (пришли из провайдера),
пересчитывает baseline автора и trend_score. В сеть НЕ ходит.
"""
from __future__ import annotations

import logging
import math
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trend_item import TrendItem
from app.services.analysis.creator_baseline import recalc_for_author

logger = logging.getLogger(__name__)

MIN_ITEMS_FOR_BASELINE = 3

# Платформы, где мы ДОВЕРЯЕМ полю views для расчёта ER.
VIEWS_TRUSTED = {"tiktok"}


def compute_engagement_score(
    likes: int,
    comments: int,
    views: Optional[int] = None,
    baseline_likes: Optional[float] = None,
    trust_views: bool = False,
) -> float:
    """
    trust_views=True + views>0  -> ER-формула (likes+comments)/views*100
    иначе -> относительно baseline автора либо лог-формула по лайкам.
    """
    likes = likes or 0
    comments = comments or 0

    if trust_views and views and views > 0:
        eng = likes + comments
        return round((eng / views) * 100, 4)

    base = likes + comments * 2
    if baseline_likes and baseline_likes > 0:
        return round(base / baseline_likes, 4)
    if base <= 0:
        return 0.0
    return round(math.log10(base + 1) * 3, 4)


async def enrich_trend_item(
    db: AsyncSession,
    item: TrendItem,
    *,
    commit: bool = False,
) -> dict:
    """
    Пересчитывает baseline автора и trend_score по УЖЕ имеющимся в item метрикам.
    Никаких сетевых запросов (в т.ч. RapidAPI) не делает.
    """
    report = {
        "ok": False,
        "item_id": item.id,
        "url": item.url,
        "platform": item.platform,
        "before": {
            "author": item.author_username,
            "likes": item.likes,
            "comments": item.comments,
            "views": item.views,
            "trend_score": item.trend_score,
        },
        "after": None,
        "error": None,
    }

    platform = (item.platform or "").lower()
    trust_views = platform in VIEWS_TRUSTED

    # views: доверяем только там, где платформа их отдаёт достоверно (tiktok).
    # Для IG/YT достоверных просмотров нет — в скоринге их не используем.
    views_for_score = item.views if trust_views else 0

    # baseline автора (по уже сохранённым роликам этого автора)
    stats = None
    if item.author_username:
        try:
            stats = await recalc_for_author(
                db, item.workspace_id, platform, item.author_username, commit=False
            )
        except Exception as e:
            logger.warning("baseline recalc failed for %s: %s", item.author_username, e)

    baseline_likes = None
    if (
        stats is not None
        and getattr(stats, "videos_count", 0) >= MIN_ITEMS_FOR_BASELINE
        and getattr(stats, "avg_likes", None)
    ):
        baseline_likes = stats.avg_likes

    item.trend_score = compute_engagement_score(
        likes=item.likes or 0,
        comments=item.comments or 0,
        views=views_for_score or 0,
        baseline_likes=baseline_likes,
        trust_views=trust_views,
    )

    report["after"] = {
        "author": item.author_username,
        "likes": item.likes,
        "comments": item.comments,
        "views": item.views,
        "trend_score": item.trend_score,
    }
    report["ok"] = True

    if commit:
        await db.commit()
    return report
