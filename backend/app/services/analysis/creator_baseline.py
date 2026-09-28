"""Creator baseline — базовая линия автора.

Считает агрегаты по всем роликам одного автора (в рамках workspace + platform)
и сохраняет/обновляет запись CreatorStats.

Зачем: аномалия ролика ОТНОСИТЕЛЬНО автора важнее абсолютных просмотров.
Ролик на 50k у автора со средними 5k — вирус (×10), а у миллионника — провал.

Основная точка входа:
    recalc_for_authors(db, workspace_id, platform, usernames)
        — пересчитать baseline для набора авторов, затронутых при синке.

Вспомогательное:
    viral_multiplier(views, baseline) — во сколько раз ролик выше медианы автора.
"""
from __future__ import annotations

from datetime import datetime, timezone
from statistics import mean, median
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trend_item import TrendItem
from app.models.creator_stats import CreatorStats


def _safe_ratio(numer: float, denom: float) -> float:
    if not denom:
        return 0.0
    return numer / denom


def _compute_growth_rate(items_sorted_by_date: list[TrendItem]) -> Optional[float]:
    """Темп роста: средние просмотры свежей половины vs старой половины.

    items_sorted_by_date — ролики автора, отсортированные по published_at ASC.
    Возвращает относительный прирост: (fresh_avg - old_avg) / old_avg.
    None, если данных мало (< 4 роликов) или у старой половины нулевые просмотры.
    """
    n = len(items_sorted_by_date)
    if n < 4:
        return None

    half = n // 2
    old = items_sorted_by_date[:half]
    fresh = items_sorted_by_date[half:]

    old_avg = mean([(it.views or 0) for it in old]) if old else 0.0
    fresh_avg = mean([(it.views or 0) for it in fresh]) if fresh else 0.0

    if old_avg <= 0:
        return None
    return (fresh_avg - old_avg) / old_avg


async def recalc_for_author(
    db: AsyncSession,
    workspace_id: int,
    platform: str,
    author_username: str,
    *,
    commit: bool = False,
) -> Optional[CreatorStats]:
    """Пересчитать baseline одного автора. Возвращает CreatorStats (или None)."""
    username = (author_username or "").strip()
    if not username or username.lower() == "unknown":
        return None

    res = await db.execute(
        select(TrendItem).where(
            TrendItem.workspace_id == workspace_id,
            TrendItem.platform == platform,
            TrendItem.author_username == username,
        )
    )
    items = res.scalars().all()
    if not items:
        return None

    views = [(it.views or 0) for it in items]
    likes = [(it.likes or 0) for it in items]
    comments = [(it.comments or 0) for it in items]

    videos_count = len(items)
    avg_views = float(mean(views)) if views else 0.0
    median_views = float(median(views)) if views else 0.0
    avg_likes = float(mean(likes)) if likes else 0.0
    avg_comments = float(mean(comments)) if comments else 0.0

    # средний ER по каждому ролику, где есть просмотры
    er_values = []
    for it in items:
        v = it.views or 0
        if v > 0:
            eng = (it.likes or 0) + (it.comments or 0) + (it.shares or 0) + (it.saves or 0)
            er_values.append(_safe_ratio(eng, v))
    avg_er = float(mean(er_values)) if er_values else 0.0

    # followers — берём максимум из известных (0 игнорим)
    followers_vals = [(it.author_followers_count or 0) for it in items]
    followers_max = max(followers_vals) if followers_vals else 0
    followers_count = followers_max if followers_max > 0 else None

    # growth: нужны published_at
    dated = [it for it in items if it.published_at is not None]
    dated.sort(key=lambda it: it.published_at)
    growth_rate = _compute_growth_rate(dated)

    # upsert
    res = await db.execute(
        select(CreatorStats).where(
            CreatorStats.workspace_id == workspace_id,
            CreatorStats.platform == platform,
            CreatorStats.author_username == username,
        )
    )
    stats = res.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if stats is None:
        stats = CreatorStats(
            workspace_id=workspace_id,
            platform=platform,
            author_username=username,
        )
        db.add(stats)

    stats.videos_count = videos_count
    stats.avg_views = avg_views
    stats.median_views = median_views
    stats.avg_likes = avg_likes
    stats.avg_comments = avg_comments
    stats.avg_engagement_rate = avg_er
    stats.growth_rate = growth_rate
    stats.followers_count = followers_count
    stats.last_recalculated_at = now

    if commit:
        await db.commit()

    return stats


async def recalc_for_authors(
    db: AsyncSession,
    workspace_id: int,
    platform: str,
    usernames: Iterable[str],
    *,
    commit: bool = True,
) -> int:
    """Пересчитать baseline для набора авторов. Возвращает кол-во обработанных."""
    # уникализируем и чистим
    seen: set[str] = set()
    processed = 0
    for raw in usernames:
        u = (raw or "").strip()
        if not u or u.lower() == "unknown" or u in seen:
            continue
        seen.add(u)
        stats = await recalc_for_author(
            db, workspace_id, platform, u, commit=False
        )
        if stats is not None:
            processed += 1

    if commit and processed:
        await db.commit()
    return processed


def viral_multiplier(views: Optional[int], stats: Optional[CreatorStats]) -> Optional[float]:
    """Во сколько раз ролик выше базовой линии автора (по медиане просмотров).

    Медиана устойчивее к выбросам, чем среднее. Если базы нет — None.
    """
    if not stats or not stats.median_views or stats.median_views <= 0:
        return None
    v = views or 0
    return round(v / stats.median_views, 2)
