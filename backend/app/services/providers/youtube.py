"""
YouTube-провайдер.

Архитектура:
  • RSS (бесплатно, без ключа) — список последних видео канала.
      https://www.youtube.com/feeds/videos.xml?channel_id=UCxxxx
    Работает ВСЕГДА. Даёт: external_id, url, title, published_at, author.
    Метрик (views/likes) в RSS нет — они догружаются через Data API
    методом _enrich_with_stats (если задан YOUTUBE_API_KEY).

  • YouTube Data API v3 (нужен YOUTUBE_API_KEY) — метрики и поиск.
      - fetch_metrics(video_id) -> views/likes/comments
      - fetch_items(query, ...) для youtube_search
      - fetch_profile — резолв канала
      - _enrich_with_stats(items) — батч-догрузка метрик для RSS/поиска

Если ключа нет — RSS-часть живёт, метрики остаются пустыми (None),
Data-часть кидает понятную ошибку.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import List, Optional
from xml.etree import ElementTree as ET

import httpx
from dotenv import load_dotenv

from app.services.providers.base import (
    PlatformProvider,
    ProfileData,
    ItemData,
    MetricsData,
)

load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()

RSS_FEED_URL = "https://www.youtube.com/feeds/videos.xml"
DATA_API_BASE = "https://www.googleapis.com/youtube/v3"
WATCH_URL = "https://www.youtube.com/watch?v={vid}"

# XML namespaces в атом-фиде ютуба
_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

_TIMEOUT = httpx.Timeout(20.0, connect=10.0)


def _to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class YouTubeProvider(PlatformProvider):
    platform = "youtube"
    supported_source_types = ("youtube_channel", "youtube_search")

    # ---------- helpers ----------
    @property
    def _has_data_api(self) -> bool:
        return bool(YOUTUBE_API_KEY)

    def _require_data_api(self) -> None:
        if not self._has_data_api:
            raise RuntimeError(
                "YouTube Data API недоступен: не задан YOUTUBE_API_KEY в .env"
            )

    @staticmethod
    def _extract_channel_id(query: str) -> Optional[str]:
        """Достаёт channel_id (UC...) из ссылки или самой строки."""
        if not query:
            return None
        q = query.strip()
        # уже голый id
        if re.fullmatch(r"UC[\w-]{20,}", q):
            return q
        m = re.search(r"channel/(UC[\w-]{20,})", q)
        if m:
            return m.group(1)
        return None

    async def _resolve_channel_id(self, query: str) -> str:
        """Возвращает channel_id. Если дан @handle/username — резолвит через Data API.

        channel_id (UC...) НЕ меняется никогда, поэтому кэшируем в Redis навсегда:
        первый резолв стоит 1-100 units, все последующие sync — 0 units.
        """
        cid = self._extract_channel_id(query)
        if cid:
            return cid  # уже готовый UC... — резолв не нужен (0 units)

        # --- кэш handle -> channel_id (навсегда) ---
        try:
            from app.services.quota import get_redis
            _r = get_redis()
        except Exception:
            _r = None

        cache_key = f"yt_cid:{query.strip().lower().lstrip('@')}"
        if _r is not None:
            try:
                cached = await _r.get(cache_key)
                if cached:
                    if isinstance(cached, bytes):
                        cached = cached.decode()
                    return cached  # 0 units — взяли из кэша
            except Exception:
                pass  # Redis недоступен — не ломаем резолв, просто идём в API

        async def _cache(value: str) -> str:
            if _r is not None and value:
                try:
                    await _r.set(cache_key, value)  # без TTL — id вечен
                except Exception:
                    pass
            return value

        # нужен Data API, чтобы превратить handle в channel_id
        self._require_data_api()
        handle = query.strip().lstrip("@")
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            # сначала пробуем forHandle (новые @-хендлы) — 1 unit
            r = await client.get(
                f"{DATA_API_BASE}/channels",
                params={"part": "id", "forHandle": handle, "key": YOUTUBE_API_KEY},
            )
            data = r.json()
            items = data.get("items") or []
            if items:
                return await _cache(items[0]["id"])

            # запасной вариант — поиск по каналу (100 units, поэтому важно кэшировать!)
            r = await client.get(
                f"{DATA_API_BASE}/search",
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "channel",
                    "maxResults": 1,
                    "key": YOUTUBE_API_KEY,
                },
            )
            data = r.json()
            items = data.get("items") or []
            if items:
                return await _cache(items[0]["snippet"]["channelId"])

        raise ValueError(f"Не удалось определить channel_id для '{query}'")

    # ---------- Data API: батч-догрузка метрик ----------
    async def _enrich_with_stats(self, items: List[ItemData]) -> List[ItemData]:
        """Догружает views/likes/comments батчами через videos.list.

        Идёт по id пачками до 50 (лимит Data API), 1 unit квоты на пачку.
        Если ключа нет / запрос упал / квота кончилась — молча оставляем
        метрики как есть (None), чтобы НЕ ронять весь sync из-за метрик.
        """
        if not self._has_data_api or not items:
            return items

        ids = [it.external_id for it in items if it.external_id]
        if not ids:
            return items

        stats_map: dict[str, dict] = {}
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            for i in range(0, len(ids), 50):
                chunk = ids[i : i + 50]
                try:
                    r = await client.get(
                        f"{DATA_API_BASE}/videos",
                        params={
                            "part": "statistics",
                            "id": ",".join(chunk),
                            "key": YOUTUBE_API_KEY,
                        },
                    )
                    r.raise_for_status()
                    for v in r.json().get("items", []):
                        vid = v.get("id")
                        if vid:
                            stats_map[vid] = v.get("statistics") or {}
                except Exception:
                    # метрики не критичны — продолжаем без падения
                    continue

        for it in items:
            st = stats_map.get(it.external_id)
            if not st:
                continue
            it.metrics.views = _to_int(st.get("viewCount"))
            it.metrics.likes = _to_int(st.get("likeCount"))
            it.metrics.comments = _to_int(st.get("commentCount"))
            if it.metrics.raw is None:
                it.metrics.raw = {}
            it.metrics.raw.update(st)

        return items

    # ---------- RSS: список видео канала ----------
    async def _fetch_items_rss(self, channel_id: str, limit: int) -> List[ItemData]:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(RSS_FEED_URL, params={"channel_id": channel_id})
            r.raise_for_status()
            xml = r.text

        root = ET.fromstring(xml)
        author = root.findtext("atom:author/atom:name", namespaces=_NS)
        result: List[ItemData] = []

        for entry in root.findall("atom:entry", _NS):
            vid = entry.findtext("yt:videoId", namespaces=_NS)
            if not vid:
                continue
            title = entry.findtext("atom:title", namespaces=_NS)
            published = entry.findtext("atom:published", namespaces=_NS)
            published_at: Optional[datetime] = None
            if published:
                try:
                    published_at = datetime.fromisoformat(
                        published.replace("Z", "+00:00")
                    )
                except ValueError:
                    published_at = None

            media_group = entry.find("media:group", _NS)
            description = None
            thumbnail_url = None
            if media_group is not None:
                description = media_group.findtext("media:description", namespaces=_NS)
                thumb = media_group.find("media:thumbnail", _NS)
                if thumb is not None:
                    thumbnail_url = thumb.get("url")

            result.append(
                ItemData(
                    external_id=vid,
                    url=WATCH_URL.format(vid=vid),
                    platform=self.platform,
                    title=title,
                    description=description,
                    caption=title,
                    author_username=author,
                    author_external_id=channel_id,
                    thumbnail_url=thumbnail_url,
                    published_at=published_at,
                    raw={"source": "rss"},
                )
            )
            if len(result) >= limit:
                break

        # догружаем метрики (views/likes/comments) через Data API
        return await self._enrich_with_stats(result)

    # ---------- Data API: поиск ----------
    async def _fetch_items_search(self, query: str, limit: int) -> List[ItemData]:
        self._require_data_api()
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(
                f"{DATA_API_BASE}/search",
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "maxResults": min(limit, 50),
                    "key": YOUTUBE_API_KEY,
                },
            )
            r.raise_for_status()
            data = r.json()

        result: List[ItemData] = []
        for it in data.get("items", []):
            vid = (it.get("id") or {}).get("videoId")
            if not vid:
                continue
            sn = it.get("snippet") or {}
            published_at = None
            if sn.get("publishedAt"):
                try:
                    published_at = datetime.fromisoformat(
                        sn["publishedAt"].replace("Z", "+00:00")
                    )
                except ValueError:
                    pass
            thumb = ((sn.get("thumbnails") or {}).get("high") or {}).get("url")
            result.append(
                ItemData(
                    external_id=vid,
                    url=WATCH_URL.format(vid=vid),
                    platform=self.platform,
                    title=sn.get("title"),
                    description=sn.get("description"),
                    caption=sn.get("title"),
                    author_username=sn.get("channelTitle"),
                    author_external_id=sn.get("channelId"),
                    thumbnail_url=thumb,
                    published_at=published_at,
                    raw={"source": "data_api_search"},
                )
            )

        # search.list не отдаёт статистику — догружаем метрики батчем
        return await self._enrich_with_stats(result)

    # ---------- Публичный интерфейс ----------
    async def fetch_items(self, query: str, *, limit: int = 20) -> List[ItemData]:
        """
        Для youtube_channel — идём в RSS (без ключа) + догрузка метрик.
        Для youtube_search — идём в Data API.
        Тип определяем эвристикой: если это канал/handle/ссылка — RSS,
        иначе трактуем как поисковый запрос.
        """
        cid = self._extract_channel_id(query)
        if cid:
            return await self._fetch_items_rss(cid, limit)

        # handle типа @name или channel/... ссылка -> резолвим и берём RSS
        q = query.strip()
        looks_like_channel = q.startswith("@") or "youtube.com/" in q
        if looks_like_channel:
            resolved = await self._resolve_channel_id(q)
            return await self._fetch_items_rss(resolved, limit)

        # иначе — поиск
        return await self._fetch_items_search(q, limit)

    async def fetch_profile(self, query: str) -> ProfileData:
        self._require_data_api()
        channel_id = await self._resolve_channel_id(query)
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(
                f"{DATA_API_BASE}/channels",
                params={
                    "part": "snippet,statistics",
                    "id": channel_id,
                    "key": YOUTUBE_API_KEY,
                },
            )
            r.raise_for_status()
            data = r.json()

        items = data.get("items") or []
        if not items:
            raise ValueError(f"Канал не найден: {query}")

        ch = items[0]
        sn = ch.get("snippet") or {}
        stats = ch.get("statistics") or {}

        return ProfileData(
            external_id=channel_id,
            username=(sn.get("customUrl") or "").lstrip("@") or None,
            display_name=sn.get("title"),
            url=f"https://www.youtube.com/channel/{channel_id}",
            platform=self.platform,
            followers_count=_to_int(stats.get("subscriberCount")),
            posts_count=_to_int(stats.get("videoCount")),
            avatar_url=((sn.get("thumbnails") or {}).get("high") or {}).get("url"),
            bio=sn.get("description"),
            raw={"source": "data_api_channels"},
        )

    async def fetch_metrics(self, external_id: str) -> MetricsData:
        self._require_data_api()
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(
                f"{DATA_API_BASE}/videos",
                params={
                    "part": "statistics",
                    "id": external_id,
                    "key": YOUTUBE_API_KEY,
                },
            )
            r.raise_for_status()
            data = r.json()

        items = data.get("items") or []
        if not items:
            raise ValueError(f"Видео не найдено: {external_id}")

        stats = items[0].get("statistics") or {}

        return MetricsData(
            views=_to_int(stats.get("viewCount")),
            likes=_to_int(stats.get("likeCount")),
            comments=_to_int(stats.get("commentCount")),
            raw=stats,
        )

    async def healthcheck(self) -> bool:
        # RSS доступен всегда; полноценно "здоров" — если есть и Data API ключ.
        return self._has_data_api
