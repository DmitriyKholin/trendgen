from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.instagram_media import InstagramMedia


def _parse_ig_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        # Meta: 2024-01-15T12:34:56+0000
        v = value.replace("+0000", "+00:00")
        dt = datetime.fromisoformat(v)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _insight_value(insights: dict[str, Any] | None, name: str) -> Any:
    if not insights:
        return None
    raw = insights.get(name)
    if raw is None:
        return None
    if isinstance(raw, dict):
        # иногда {values: [{value: N}]}
        vals = raw.get("values")
        if isinstance(vals, list) and vals:
            return vals[0].get("value")
        return raw.get("value", raw)
    return raw


async def get_by_id(
    db: AsyncSession,
    media_id: int,
) -> Optional[InstagramMedia]:
    res = await db.execute(
        select(InstagramMedia).where(InstagramMedia.id == media_id)
    )
    return res.scalar_one_or_none()


async def get_by_account_and_ig_media(
    db: AsyncSession,
    *,
    instagram_account_id: int,
    ig_media_id: str,
) -> Optional[InstagramMedia]:
    res = await db.execute(
        select(InstagramMedia).where(
            InstagramMedia.instagram_account_id == instagram_account_id,
            InstagramMedia.ig_media_id == ig_media_id,
        )
    )
    return res.scalar_one_or_none()


async def upsert_media_item(
    db: AsyncSession,
    *,
    workspace_id: int,
    instagram_account_id: int,
    media: dict[str, Any],
    insights: dict[str, Any] | None = None,
    commit: bool = False,
) -> InstagramMedia:
    """
    media — item из Graph /{ig-user-id}/media
    insights — map metric_name -> value (или raw)
    """
    ig_media_id = str(media.get("id") or "")
    if not ig_media_id:
        raise ValueError("media without id")

    existing = await get_by_account_and_ig_media(
        db,
        instagram_account_id=instagram_account_id,
        ig_media_id=ig_media_id,
    )

    now = datetime.now(timezone.utc)
    published_at = _parse_ig_timestamp(media.get("timestamp"))

    plays = (
        _insight_value(insights, "plays")
        or _insight_value(insights, "views")
        or _insight_value(insights, "ig_reels_aggregated_all_plays_count")
    )
    reach = _insight_value(insights, "reach")
    shares = _insight_value(insights, "shares")
    saves = _insight_value(insights, "saved")
    total_interactions = _insight_value(insights, "total_interactions")
    avg_watch = _insight_value(insights, "ig_reels_avg_watch_time")

    def _as_int(v: Any) -> int | None:
        if v is None:
            return None
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    def _as_float(v: Any) -> float | None:
        if v is None:
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    fields = {
        "permalink": media.get("permalink"),
        "caption": media.get("caption"),
        "media_type": media.get("media_type"),
        "product_type": media.get("media_product_type"),
        "thumbnail_url": media.get("thumbnail_url") or media.get("media_url"),
        "media_url": media.get("media_url"),
        "published_at": published_at,
        "like_count": _as_int(media.get("like_count")) or 0,
        "comments_count": _as_int(media.get("comments_count")) or 0,
        "insights": insights,
        "raw_payload": {"media": media, "insights": insights},
        "plays": _as_int(plays),
        "reach": _as_int(reach),
        "shares": _as_int(shares),
        "saves": _as_int(saves),
        "total_interactions": _as_int(total_interactions),
        "avg_watch_time": _as_float(avg_watch),
        "last_synced_at": now,
    }

    if existing:
        for k, v in fields.items():
            setattr(existing, k, v)
        db.add(existing)
        if commit:
            await db.commit()
            await db.refresh(existing)
        return existing

    obj = InstagramMedia(
        workspace_id=workspace_id,
        instagram_account_id=instagram_account_id,
        ig_media_id=ig_media_id,
        **fields,
    )
    db.add(obj)
    if commit:
        await db.commit()
        await db.refresh(obj)
    return obj


async def list_by_account(
    db: AsyncSession,
    *,
    instagram_account_id: int,
    product_type: str | None = None,
    media_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[InstagramMedia], int]:
    filters = [InstagramMedia.instagram_account_id == instagram_account_id]
    if product_type:
        filters.append(InstagramMedia.product_type == product_type.upper())
    if media_type:
        filters.append(InstagramMedia.media_type == media_type.upper())

    count_q = select(func.count()).select_from(InstagramMedia).where(*filters)
    total = int((await db.execute(count_q)).scalar_one())

    q = (
        select(InstagramMedia)
        .where(*filters)
        .order_by(
            InstagramMedia.published_at.desc().nullslast(),
            InstagramMedia.id.desc(),
        )
        .limit(min(max(limit, 1), 200))
        .offset(max(offset, 0))
    )
    res = await db.execute(q)
    return list(res.scalars().all()), total


async def list_by_workspace(
    db: AsyncSession,
    *,
    workspace_id: int,
    product_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[InstagramMedia], int]:
    filters = [InstagramMedia.workspace_id == workspace_id]
    if product_type:
        filters.append(InstagramMedia.product_type == product_type.upper())

    count_q = select(func.count()).select_from(InstagramMedia).where(*filters)
    total = int((await db.execute(count_q)).scalar_one())

    q = (
        select(InstagramMedia)
        .where(*filters)
        .order_by(
            InstagramMedia.published_at.desc().nullslast(),
            InstagramMedia.id.desc(),
        )
        .limit(min(max(limit, 1), 200))
        .offset(max(offset, 0))
    )
    res = await db.execute(q)
    return list(res.scalars().all()), total


async def count_by_account(db: AsyncSession, instagram_account_id: int) -> int:
    q = select(func.count()).select_from(InstagramMedia).where(
        InstagramMedia.instagram_account_id == instagram_account_id
    )
    return int((await db.execute(q)).scalar_one())


def _round_or_none(v: Any, digits: int = 2) -> float | None:
    if v is None:
        return None
    try:
        return round(float(v), digits)
    except (TypeError, ValueError):
        return None


async def calculate_benchmarks(
    db: AsyncSession,
    *,
    workspace_id: int,
    instagram_account_id: int | None = None,
    product_type: str | None = "REELS",
    days: int | None = None,
) -> dict[str, Any]:
    """
    ToDo 12.2: средние views / engagement / saves / comments.
    Follower growth — null, пока нет истории снапшотов.
    """
    filters = [InstagramMedia.workspace_id == workspace_id]
    if instagram_account_id is not None:
        filters.append(
            InstagramMedia.instagram_account_id == instagram_account_id
        )
    if product_type:
        filters.append(InstagramMedia.product_type == product_type.upper())
    if days is not None and days > 0:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        filters.append(InstagramMedia.published_at >= since)

    # interactions fallback: likes + comments + saves + shares
    interactions_expr = func.coalesce(
        InstagramMedia.total_interactions,
        func.coalesce(InstagramMedia.like_count, 0)
        + func.coalesce(InstagramMedia.comments_count, 0)
        + func.coalesce(InstagramMedia.saves, 0)
        + func.coalesce(InstagramMedia.shares, 0),
    )

    eng_rate_expr = case(
        (
            (InstagramMedia.plays.is_not(None)) & (InstagramMedia.plays > 0),
            interactions_expr * 100.0 / InstagramMedia.plays,
        ),
        else_=None,
    )

    agg_q = select(
        func.count(InstagramMedia.id),
        func.count(InstagramMedia.plays),  # sample with views
        func.avg(InstagramMedia.plays),
        func.avg(InstagramMedia.like_count),
        func.avg(InstagramMedia.comments_count),
        func.avg(InstagramMedia.saves),
        func.avg(InstagramMedia.shares),
        func.avg(InstagramMedia.reach),
        func.avg(InstagramMedia.total_interactions),
        func.avg(InstagramMedia.avg_watch_time),
        func.avg(eng_rate_expr),
    ).where(*filters)

    row = (await db.execute(agg_q)).one()
    (
        media_count,
        sample_with_plays,
        avg_views,
        avg_likes,
        avg_comments,
        avg_saves,
        avg_shares,
        avg_reach,
        avg_total_interactions,
        avg_watch_time,
        avg_engagement_rate,
    ) = row

    # percentiles по plays (PostgreSQL)
    p50 = p75 = p90 = None
    if int(media_count or 0) > 0:
        perc_q = select(
            func.percentile_cont(0.5).within_group(InstagramMedia.plays),
            func.percentile_cont(0.75).within_group(InstagramMedia.plays),
            func.percentile_cont(0.9).within_group(InstagramMedia.plays),
        ).where(
            *filters,
            InstagramMedia.plays.is_not(None),
        )
        try:
            p50, p75, p90 = (await db.execute(perc_q)).one()
        except Exception:
            # если percentile недоступен — просто пропускаем
            p50 = p75 = p90 = None

    return {
        "media_count": int(media_count or 0),
        "sample_size": int(sample_with_plays or 0),
        "avg_views": _round_or_none(avg_views),
        "avg_likes": _round_or_none(avg_likes),
        "avg_comments": _round_or_none(avg_comments),
        "avg_saves": _round_or_none(avg_saves),
        "avg_shares": _round_or_none(avg_shares),
        "avg_reach": _round_or_none(avg_reach),
        "avg_total_interactions": _round_or_none(avg_total_interactions),
        "avg_watch_time": _round_or_none(avg_watch_time, 3),
        "avg_engagement_rate": _round_or_none(avg_engagement_rate),
        "p50_views": _round_or_none(p50),
        "p75_views": _round_or_none(p75),
        "p90_views": _round_or_none(p90),
        "avg_follower_growth": None,
        "follower_growth_note": (
            "Средний рост подписчиков появится после хранения "
            "исторических снапшотов followers_count (следующий этап)."
        ),
    }