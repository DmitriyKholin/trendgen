"""
Фоны для сцен (Фаза 5.1).

Цепочка фолбэков (рендер НИКОГДА не падает из-за стоков):
  1. Pexels video (портретный футаж)   — основной источник
  2. Pixabay video                     — запасной (короткий таймаут, тихий скип)
  3. Pexels photo (портретное фото)    — если видео не нашлось
  4. Генеративный градиент (ffmpeg)    — гарантированный финал

Кэш: uploads/cache/backgrounds/<sha1(query+kind)>.<ext> — один и тот же
запрос не скачиваем дважды (кэш чистится уборщиком Фазы 7).

Лицензии: Pexels License / Pixabay Content License — free for commercial
use, no attribution, модификация разрешена (мы делаем производные ролики).
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import random
from dataclasses import dataclass
from typing import Any, Optional

import httpx


PEXELS_VIDEO_URL = "https://api.pexels.com/videos/search"
PEXELS_PHOTO_URL = "https://api.pexels.com/v1/search"
PIXABAY_VIDEO_URL = "https://pixabay.com/api/videos/"

CACHE_DIR = "uploads/cache/backgrounds"

# Таймауты: Pexels — рабочая лошадка; Pixabay режет датацентровые IP,
# поэтому ждём его недолго и молча идём дальше.
PEXELS_TIMEOUT = 30.0
PIXABAY_TIMEOUT = 15.0
DOWNLOAD_TIMEOUT = 120.0

# Целевой кадр
TARGET_W, TARGET_H = 1080, 1920

# Из скольких верхних результатов выбираем случайно (разнообразие роликов)
PICK_FROM_TOP = 5

# Палитры градиентного фолбэка (тёмные — под белые сабы)
_GRADIENT_PALETTES = [
    ("0x1a1a2e", "0x16213e"),
    ("0x0f2027", "0x203a43"),
    ("0x232526", "0x414345"),
    ("0x2c003e", "0x120078"),
    ("0x000428", "0x004e92"),
]


@dataclass
class BackgroundAsset:
    path: str            # локальный файл (.mp4 или .jpg)
    kind: str            # 'video' | 'photo' | 'gradient'
    source: str          # 'pexels' | 'pixabay' | 'generated'
    query: str


def _cache_path(query: str, kind: str, ext: str) -> str:
    h = hashlib.sha1(f"{kind}:{query.lower().strip()}".encode()).hexdigest()[:16]
    os.makedirs(CACHE_DIR, exist_ok=True)
    return os.path.join(CACHE_DIR, f"{h}_{kind}.{ext}")


async def _download(client: httpx.AsyncClient, url: str, out_path: str) -> bool:
    try:
        async with client.stream("GET", url, timeout=DOWNLOAD_TIMEOUT) as r:
            if r.status_code != 200:
                return False
            tmp = out_path + ".part"
            with open(tmp, "wb") as f:
                async for chunk in r.aiter_bytes(64 * 1024):
                    f.write(chunk)
            os.replace(tmp, out_path)
        return os.path.getsize(out_path) > 0
    except Exception:
        return False


def _pick_pexels_video_file(video: dict) -> Optional[str]:
    """Портретный файл, ближайший к 1080x1920 (не тянем 4K зря)."""
    best_url, best_score = None, None
    for vf in video.get("video_files", []):
        w, h = vf.get("width") or 0, vf.get("height") or 0
        if not w or not h or w >= h:      # только портрет
            continue
        if h < 960:                        # слишком мыльно
            continue
        score = abs(h - TARGET_H) + abs(w - TARGET_W)
        if best_score is None or score < best_score:
            best_score, best_url = score, vf.get("link")
    return best_url


async def _try_pexels_video(
    client: httpx.AsyncClient, api_key: str, query: str
) -> Optional[str]:
    try:
        r = await client.get(
            PEXELS_VIDEO_URL,
            params={"query": query, "orientation": "portrait",
                    "size": "medium", "per_page": PICK_FROM_TOP},
            headers={"Authorization": api_key},
            timeout=PEXELS_TIMEOUT,
        )
        if r.status_code != 200:
            return None
        videos = r.json().get("videos") or []
        random.shuffle(videos)
        for v in videos:
            url = _pick_pexels_video_file(v)
            if url:
                return url
    except Exception:
        pass
    return None


async def _try_pixabay_video(
    client: httpx.AsyncClient, api_key: str, query: str
) -> Optional[str]:
    try:
        r = await client.get(
            PIXABAY_VIDEO_URL,
            params={"key": api_key, "q": query, "per_page": PICK_FROM_TOP},
            timeout=PIXABAY_TIMEOUT,
        )
        if r.status_code != 200:
            return None
        hits = r.json().get("hits") or []
        random.shuffle(hits)
        for h in hits:
            files = h.get("videos") or {}
            for size in ("large", "medium"):
                f = files.get(size) or {}
                if f.get("url") and (f.get("height") or 0) >= 960:
                    return f["url"]
    except Exception:
        pass
    return None


async def _try_pexels_photo(
    client: httpx.AsyncClient, api_key: str, query: str
) -> Optional[str]:
    try:
        r = await client.get(
            PEXELS_PHOTO_URL,
            params={"query": query, "orientation": "portrait",
                    "per_page": PICK_FROM_TOP},
            headers={"Authorization": api_key},
            timeout=PEXELS_TIMEOUT,
        )
        if r.status_code != 200:
            return None
        photos = r.json().get("photos") or []
        random.shuffle(photos)
        for p in photos:
            url = (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("large")
            if url:
                return url
    except Exception:
        pass
    return None


async def _generate_gradient(out_path: str, duration: float) -> str:
    """Гарантированный фолбэк: тёмный градиент с лёгким движением."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    c1, c2 = random.choice(_GRADIENT_PALETTES)
    src = (
        f"gradients=s={TARGET_W}x{TARGET_H}:c0={c1}:c1={c2}"
        f":x0=0:y0=0:x1=0:y1={TARGET_H}:speed=0.02:d={duration:.2f}"
    )
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", src,
        "-r", "30", "-c:v", "libx264", "-preset", "fast",
        "-pix_fmt", "yuv420p", out_path,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"gradient ffmpeg failed: {err.decode(errors='ignore')[:300]}")
    return out_path


async def get_scene_background(
    query: str,
    *,
    duration: float,
    scene_index: int = 1,
    out_dir: str = CACHE_DIR,
) -> BackgroundAsset:
    """
    Фон для одной сцены. Пробует цепочку источников, возвращает ВСЕГДА
    (последний фолбэк — градиент, он не может не сработать).
    """
    query = (query or "abstract background").strip()
    pexels_key = os.getenv("PEXELS_API_KEY") or ""
    pixabay_key = os.getenv("PIXABAY_API_KEY") or ""

    async with httpx.AsyncClient(follow_redirects=True) as client:
        # 1) Pexels video
        if pexels_key:
            cache = _cache_path(query, "video", "mp4")
            if os.path.exists(cache):
                return BackgroundAsset(cache, "video", "pexels", query)
            url = await _try_pexels_video(client, pexels_key, query)
            if url and await _download(client, url, cache):
                return BackgroundAsset(cache, "video", "pexels", query)

        # 2) Pixabay video (короткий таймаут, тихий скип)
        if pixabay_key:
            cache = _cache_path(query, "pixvideo", "mp4")
            if os.path.exists(cache):
                return BackgroundAsset(cache, "video", "pixabay", query)
            url = await _try_pixabay_video(client, pixabay_key, query)
            if url and await _download(client, url, cache):
                return BackgroundAsset(cache, "video", "pixabay", query)

        # 3) Pexels photo
        if pexels_key:
            cache = _cache_path(query, "photo", "jpg")
            if os.path.exists(cache):
                return BackgroundAsset(cache, "photo", "pexels", query)
            url = await _try_pexels_photo(client, pexels_key, query)
            if url and await _download(client, url, cache):
                return BackgroundAsset(cache, "photo", "pexels", query)

    # 4) Градиент — всегда срабатывает
    os.makedirs(out_dir, exist_ok=True)
    grad = os.path.join(out_dir, f"gradient_scene_{scene_index:02d}.mp4")
    await _generate_gradient(grad, duration)
    return BackgroundAsset(grad, "gradient", "generated", query)


async def get_backgrounds_for_scenes(
    scenes: list[dict[str, Any]],
    *,
    out_dir: str,
) -> list[dict[str, Any]]:
    """
    Фон под КАЖДУЮ сцену (по её background_query из Фазы 2).
    Возвращает новый список сцен с background_path / background_kind.
    """
    updated: list[dict[str, Any]] = []
    for sc in scenes:
        asset = await get_scene_background(
            sc.get("background_query") or "",
            duration=float(sc.get("duration") or 6.0),
            scene_index=int(sc.get("index") or (len(updated) + 1)),
            out_dir=out_dir,
        )
        new_sc = dict(sc)
        new_sc["background_path"] = asset.path
        new_sc["background_kind"] = asset.kind
        new_sc["background_source"] = asset.source
        updated.append(new_sc)
    return updated
