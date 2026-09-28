"""
Instagram media + insights sync (Graph API).
ToDo 11.4 — fetch media, upsert, optional insights.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.crud import crud_instagram_account, crud_instagram_media
from app.models.instagram_account import InstagramAccount
from app.crud.crud_instagram_account import get_plain_token

logger = logging.getLogger(__name__)
# не светить access_token в URL логов httpx
logging.getLogger("httpx").setLevel(logging.WARNING)

GRAPH_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"

# Media object fields (likes/comments — здесь, не в insights)
MEDIA_FIELDS = (
    "id,caption,media_type,media_product_type,permalink,thumbnail_url,"
    "media_url,timestamp,like_count,comments_count,shortcode"
)

# Insights: не мешать likes/comments (они media-level; batch с ними часто 400)
REELS_INSIGHT_METRICS = [
    "views",
    "reach",
    "saved",
    "shares",
    "total_interactions",
    "ig_reels_avg_watch_time",
    "ig_reels_video_view_total_time",
    "likes",
    "comments",
]

VIDEO_INSIGHT_METRICS = [
    "views",
    "reach",
    "saved",
    "shares",
    "total_interactions",
]

IMAGE_INSIGHT_METRICS = [
    "impressions",
    "reach",
    "saved",
    "shares",
    "total_interactions",
]


class GraphAPIError(Exception):
    def __init__(self, message: str, status_code: int = 0, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


async def graph_get(
    path: str,
    access_token: str,
    params: Optional[dict[str, Any]] = None,
    *,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """GET Graph API. Token только в params, не логируем полный URL."""
    q = dict(params or {})
    q["access_token"] = access_token
    url = path if path.startswith("http") else f"{GRAPH_BASE}/{path.lstrip('/')}"

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(url, params=q)

    if resp.status_code >= 400:
        try:
            body = resp.json()
        except Exception:
            body = resp.text[:500]
        err = body.get("error", {}) if isinstance(body, dict) else {}
        msg = err.get("message") or str(body)[:300]
        # без token
        logger.warning(
            "Graph GET %s -> %s: %s",
            path.split("?")[0],
            resp.status_code,
            msg,
        )
        raise GraphAPIError(msg, status_code=resp.status_code, body=body)

    return resp.json()


async def graph_post(
    path: str,
    access_token: str,
    data: Optional[dict[str, Any]] = None,
    *,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """POST Graph API. Token в data (form), не логируем полный URL/токен.

    Ф3.2: используется для публикации (создание контейнера, media_publish).
    Симметричен graph_get по обработке ошибок (GraphAPIError с error.message).
    """
    body_data = dict(data or {})
    body_data["access_token"] = access_token
    url = path if path.startswith("http") else f"{GRAPH_BASE}/{path.lstrip('/')}"

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, data=body_data)

    if resp.status_code >= 400:
        try:
            body = resp.json()
        except Exception:
            body = resp.text[:500]
        err = body.get("error", {}) if isinstance(body, dict) else {}
        msg = err.get("message") or str(body)[:300]
        logger.warning(
            "Graph POST %s -> %s: %s",
            path.split("?")[0],
            resp.status_code,
            msg,
        )
        raise GraphAPIError(msg, status_code=resp.status_code, body=body)

    return resp.json()


def _parse_ts(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        # 2026-07-15T08:37:02+0000
        v = value.replace("+0000", "+00:00")
        if v.endswith("Z"):
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        return datetime.fromisoformat(v)
    except Exception:
        return None


def _pick_metrics(media_type: Optional[str], product_type: Optional[str]) -> list[str]:
    pt = (product_type or "").upper()
    mt = (media_type or "").upper()
    if pt == "REELS" or mt == "REELS":
        return list(REELS_INSIGHT_METRICS)
    if mt in ("VIDEO", "CAROUSEL_ALBUM"):
        return list(VIDEO_INSIGHT_METRICS)
    if mt == "IMAGE":
        return list(IMAGE_INSIGHT_METRICS)
    return list(VIDEO_INSIGHT_METRICS)


def _flatten_insights(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for row in data.get("data") or []:
        name = row.get("name")
        if not name:
            continue
        values = row.get("values") or []
        if values and isinstance(values, list) and isinstance(values[0], dict):
            out[name] = values[0].get("value")
        elif "value" in row:
            out[name] = row.get("value")
        else:
            out[name] = values
    return out


async def fetch_media_insights(
    *,
    media_id: str,
    access_token: str,
    metrics: list[str],
) -> dict[str, Any]:
    """
    Insights: сначала batch, при ошибке — по одной метрике.
    Пустой dict если Meta отказала (не валим весь sync).
    """
    if not metrics:
        return {}

    async def _call(metric_list: list[str]) -> dict[str, Any]:
        raw = await graph_get(
            f"{media_id}/insights",
            access_token,
            {"metric": ",".join(metric_list), "period": "lifetime"},
        )
        return _flatten_insights(raw)

    try:
        return await _call(metrics)
    except GraphAPIError as e:
        logger.info(
            "insights batch failed media=%s: %s — try single metrics",
            media_id,
            str(e)[:200],
        )
    except Exception as e:
        logger.info("insights batch error media=%s: %s", media_id, str(e)[:200])

    out: dict[str, Any] = {}
    for m in metrics:
        try:
            part = await _call([m])
            out.update(part)
        except Exception:
            continue
    return out


async def fetch_account_media_page(
    *,
    ig_user_id: str,
    access_token: str,
    limit: int = 25,
    after: Optional[str] = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "fields": MEDIA_FIELDS,
        "limit": min(limit, 50),
    }
    if after:
        params["after"] = after
    return await graph_get(f"{ig_user_id}/media", access_token, params)


async def iter_account_media(
    *,
    ig_user_id: str,
    access_token: str,
    max_items: int = 50,
    only_reels: bool = True,
) -> list[dict[str, Any]]:
    """Список media с пагинацией (до max_items)."""
    collected: list[dict[str, Any]] = []
    after: Optional[str] = None

    while len(collected) < max_items:
        page_limit = min(25, max_items - len(collected))
        data = await fetch_account_media_page(
            ig_user_id=ig_user_id,
            access_token=access_token,
            limit=page_limit,
            after=after,
        )
        batch = data.get("data") or []
        if not batch:
            break

        for item in batch:
            pt = (item.get("media_product_type") or "").upper()
            mt = (item.get("media_type") or "").upper()
            is_reel = pt == "REELS" or mt == "REELS"
            if only_reels and not is_reel:
                continue
            collected.append(item)
            if len(collected) >= max_items:
                break

        paging = data.get("paging") or {}
        cursors = paging.get("cursors") or {}
        after = cursors.get("after")
        if not after or not paging.get("next"):
            break

    return collected


def media_item_to_row(
    item: dict[str, Any],
    *,
    insights: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Graph media object (+ optional insights) → dict для upsert."""
    insights = insights or {}
    product_type = item.get("media_product_type") or item.get("media_type")
    media_type = item.get("media_type")

    def _num(*keys: str) -> Optional[float]:
        for k in keys:
            if k in insights and insights[k] is not None:
                try:
                    return float(insights[k])
                except (TypeError, ValueError):
                    return insights[k]  # type: ignore
        return None

    plays = _num("plays", "views")
    reach = _num("reach")
    shares = _num("shares")
    saves = _num("saved", "saves")
    total_interactions = _num("total_interactions")
    avg_watch = _num("ig_reels_avg_watch_time")
    # total watch time иногда полезен — кладём в raw insights

    return {
        "ig_media_id": str(item["id"]),
        "caption": item.get("caption"),
        "media_type": media_type,
        "product_type": product_type,
        "permalink": item.get("permalink"),
        "thumbnail_url": item.get("thumbnail_url"),
        "media_url": item.get("media_url"),
        "published_at": _parse_ts(item.get("timestamp")),
        "like_count": item.get("like_count"),
        "comments_count": item.get("comments_count"),
        "insights": insights or None,
        "plays": int(plays) if plays is not None else None,
        "reach": int(reach) if reach is not None else None,
        "shares": int(shares) if shares is not None else None,
        "saves": int(saves) if saves is not None else None,
        "total_interactions": int(total_interactions)
        if total_interactions is not None
        else None,
        "avg_watch_time": float(avg_watch) if avg_watch is not None else None,
    }


async def sync_account_media(
    db: Session,
    account: InstagramAccount,
    *,
    max_items: int = 50,
    only_reels: bool = True,
    fetch_insights: bool = True,
) -> dict[str, Any]:
    """
    Полный sync: media list → optional insights → upsert → last_synced_at.
    """
    token = get_plain_token(account)
    if not token:
        raise RuntimeError(f"account {account.id}: empty access_token after decrypt")

    ig_user_id = account.ig_user_id
    logger.info(
        "🚀 sync media account_id=%s ig_user_id=%s max=%s only_reels=%s",
        account.id,
        ig_user_id,
        max_items,
        only_reels,
    )

    raw_items = await iter_account_media(
        ig_user_id=ig_user_id,
        access_token=token,
        max_items=max_items,
        only_reels=only_reels,
    )

    insights_ok = 0
    insights_fail = 0
    upserted = 0

    for item in raw_items:
        mid = str(item.get("id") or "")
        ins: dict[str, Any] = {}
        if fetch_insights and mid:
            metrics = _pick_metrics(
                item.get("media_type"),
                item.get("media_product_type"),
            )
            try:
                ins = await fetch_media_insights(
                    media_id=mid,
                    access_token=token,
                    metrics=metrics,
                )
                if ins:
                    insights_ok += 1
                else:
                    insights_fail += 1
            except Exception as e:
                insights_fail += 1
                logger.warning("insights skip media=%s: %s", mid, str(e)[:200])
                ins = {}

        try:
            # crud ждёт Graph media (с id) + insights map (views/reach/...)
            await crud_instagram_media.upsert_media_item(
                db,
                workspace_id=account.workspace_id,
                instagram_account_id=account.id,
                media=item,
                insights=ins or None,
                commit=False,
            )
            upserted += 1
        except Exception as e:
            logger.warning(
                "upsert media fail ig_media_id=%s: %s",
                mid,
                str(e)[:300],
            )

    try:
        await db.commit()
    except Exception as e:
        logger.warning("commit after upsert failed: %s", e)
        try:
            await db.rollback()
        except Exception:
            pass

    now = datetime.now(timezone.utc)
    try:
        account.last_synced_at = now
        db.add(account)
        await db.commit()
        await db.refresh(account)
    except Exception as e:
        logger.warning("could not set last_synced_at: %s", e)
        try:
            await db.rollback()
        except Exception:
            pass

    result = {
        "account_id": account.id,
        "fetched": len(raw_items),
        "upserted": upserted,
        "insights_ok": insights_ok,
        "insights_empty": insights_fail,
        "only_reels": only_reels,
        "last_synced_at": now.isoformat(),
    }
    logger.info("✅ IG sync account=%s %s", account.id, result)
    return result


# ---------- Шаг 2.4: Hashtag Search (Graph API) ----------

# Поля для медиа хэштега (у хэштег-медиа НЕТ like_count/permalink privacy,
# но есть comments_count, caption, media_type)
HASHTAG_MEDIA_FIELDS = (
    "id,caption,media_type,permalink,media_url,"
    "comments_count,like_count,timestamp,children{media_url,media_type}"
)


async def search_hashtag_id(
    *,
    ig_user_id: str,
    access_token: str,
    hashtag: str,
) -> Optional[str]:
    """
    Получить hashtag_id по имени тега.
    GET /ig_hashtag_search?user_id=...&q=...
    Meta лимит: 30 уникальных хэштегов / 7 дней на пользователя.
    """
    tag = (hashtag or "").strip().lstrip("#")
    if not tag:
        raise ValueError("Пустой хэштег")

    data = await graph_get(
        "ig_hashtag_search",
        access_token,
        {"user_id": ig_user_id, "q": tag},
    )
    rows = data.get("data") or []
    if not rows:
        return None
    return str(rows[0].get("id")) if rows[0].get("id") else None


async def get_hashtag_media(
    *,
    ig_user_id: str,
    access_token: str,
    hashtag_id: str,
    edge: str = "top_media",  # top_media | recent_media
    limit: int = 25,
    after: Optional[str] = None,
) -> dict[str, Any]:
    """
    Медиа по хэштегу.
    GET /{hashtag_id}/top_media?user_id=...&fields=...
    edge: top_media (популярные) | recent_media (свежие за 24ч).
    """
    edge = edge if edge in ("top_media", "recent_media") else "top_media"
    params: dict[str, Any] = {
        "user_id": ig_user_id,
        "fields": HASHTAG_MEDIA_FIELDS,
        "limit": min(max(limit, 1), 50),
    }
    if after:
        params["after"] = after
    return await graph_get(f"{hashtag_id}/{edge}", access_token, params)


def hashtag_media_item_to_dict(item: dict[str, Any]) -> dict[str, Any]:
    """Graph hashtag media object → нормализованный dict для фронта."""
    return {
        "ig_media_id": str(item.get("id") or ""),
        "caption": item.get("caption"),
        "media_type": item.get("media_type"),
        "permalink": item.get("permalink"),
        "media_url": item.get("media_url"),
        "like_count": item.get("like_count"),
        "comments_count": item.get("comments_count"),
        "published_at": _parse_ts(item.get("timestamp")),
    }


async def search_hashtag_top_media(
    account: InstagramAccount,
    *,
    hashtag: str,
    edge: str = "top_media",
    limit: int = 25,
    after: Optional[str] = None,
) -> dict[str, Any]:
    """
    Полный флоу: hashtag → hashtag_id → media list.
    Возвращает {hashtag, hashtag_id, edge, items, paging_after}.
    """
    token = get_plain_token(account)
    if not token:
        raise RuntimeError(f"account {account.id}: empty access_token after decrypt")

    ig_user_id = account.ig_user_id
    tag = (hashtag or "").strip().lstrip("#")

    logger.info(
        "🔎 hashtag search account_id=%s ig_user_id=%s tag=%s edge=%s",
        account.id, ig_user_id, tag, edge,
    )

    hashtag_id = await search_hashtag_id(
        ig_user_id=ig_user_id,
        access_token=token,
        hashtag=tag,
    )
    if not hashtag_id:
        return {
            "hashtag": tag,
            "hashtag_id": None,
            "edge": edge,
            "items": [],
            "paging_after": None,
        }

    raw = await get_hashtag_media(
        ig_user_id=ig_user_id,
        access_token=token,
        hashtag_id=hashtag_id,
        edge=edge,
        limit=limit,
        after=after,
    )

    items = [hashtag_media_item_to_dict(x) for x in (raw.get("data") or [])]
    paging = raw.get("paging") or {}
    cursors = paging.get("cursors") or {}
    paging_after = cursors.get("after") if paging.get("next") else None

    return {
        "hashtag": tag,
        "hashtag_id": hashtag_id,
        "edge": edge,
        "items": items,
        "paging_after": paging_after,
    }
