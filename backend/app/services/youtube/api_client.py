import httpx
import asyncio
from datetime import datetime, timedelta, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.youtube_account import YouTubeAccount
from app.services.youtube import oauth
from app.crud.crud_youtube_account import upsert_account

async def ensure_valid_token(db: AsyncSession, account: YouTubeAccount) -> str:
    """Проверяет срок действия токена, если истек - обновляет через Google API и сохраняет в БД."""
    now = datetime.now(timezone.utc)
    # Даем запас в 2 минуты до реального истечения
    if account.token_expires_at and account.token_expires_at <= now + timedelta(minutes=2):
        if not account.refresh_token:
            raise ValueError("Срок действия токена истек, а refresh_token отсутствует. Требуется повторная авторизация.")
        
        new_tokens = await oauth.refresh_access_token(account.refresh_token)
        access_token = new_tokens["access_token"]
        expires_in = new_tokens.get("expires_in", 3599)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        
        # Обновляем токены в базе
        await upsert_account(
            db=db,
            user_id=account.user_id,
            access_token=access_token,
            refresh_token=account.refresh_token, # оставляем старый, если гугл не дал новый
            expires_at=expires_at,
            channel_id=account.channel_id,
            channel_name=account.channel_name
        )
        return access_token
    
    return account.access_token

async def get_channel_stats(access_token: str, channel_id: str) -> dict:
    """Получает статистику канала (подписчики, просмотры, кол-во видео)"""
    url = "https://www.googleapis.com/youtube/v3/channels"
    params = {"part": "statistics", "id": channel_id}
    headers = {"Authorization": f"Bearer {access_token}"}
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json()
        if not data.get("items"):
            return {}
        return data["items"][0]["statistics"]

async def get_recent_videos(access_token: str, channel_id: str, max_results: int = 10) -> list:
    """Получает список последних видео канала вместе с их статистикой"""
    # Сначала ищем последние видео
    search_url = "https://www.googleapis.com/youtube/v3/search"
    search_params = {
        "part": "snippet",
        "channelId": channel_id,
        "maxResults": max_results,
        "order": "date",
        "type": "video"
    }
    headers = {"Authorization": f"Bearer {access_token}"}
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        search_resp = await client.get(search_url, params=search_params, headers=headers)
        search_data = search_resp.json()
        
        if "items" not in search_data or not search_data["items"]:
            return []
        
        video_ids = [item["id"]["videoId"] for item in search_data["items"]]
        
        # Теперь получаем расширенную статистику по этим ID
        stats_url = "https://www.googleapis.com/youtube/v3/videos"
        stats_params = {"part": "statistics,snippet", "id": ",".join(video_ids)}
        stats_resp = await client.get(stats_url, params=stats_params, headers=headers)
        stats_data = stats_resp.json()
        
        return stats_data.get("items", [])

# ---------------------------------------------------------------------------
# Ф2.1: Resumable-загрузка видео на YouTube
# ---------------------------------------------------------------------------
import os as _os
import json as _json
from typing import Optional as _Optional


# YouTube upload quota: 1 видео = 1600 units (см. Ф2.5)
YOUTUBE_UPLOAD_QUOTA_COST = 1600

_UPLOAD_CHUNK = 8 * 1024 * 1024  # 8 МБ на чанк при стриминге тела


async def _file_chunks(file_path: str, chunk_size: int = _UPLOAD_CHUNK):
    """Async-генератор чанков файла для httpx.AsyncClient(content=...).

    Чтение файла синхронное, но вынесено в asyncio.to_thread, чтобы не
    блокировать event loop на больших видео (resumable upload).
    """
    with open(file_path, "rb") as f:
        while True:
            data = await asyncio.to_thread(f.read, chunk_size)
            if not data:
                break
            yield data


async def upload_video(
    access_token: str,
    *,
    file_path: str,
    title: str,
    description: str = "",
    tags: _Optional[list[str]] = None,
    privacy_status: str = "private",
    category_id: str = "22",
    made_for_kids: bool = False,
) -> dict:
    """
    Заливает локальный видеофайл на YouTube (resumable upload).

    Шаги:
      1) POST метаданных (snippet+status) на /upload/.../videos?uploadType=resumable
         → в ответе заголовок Location = персональный upload URL.
      2) PUT тела файла (стримом, чанками) на этот Location.
      3) Парсим videoId из финального JSON.

    Возвращает: {"video_id": ..., "url": "https://youtube.com/watch?v=...", "raw": {...}}
    Кидает RuntimeError с понятным текстом при любой ошибке Google API.

    Для Shorts: вертикальное 1080×1920 ≤ 60с + #Shorts в title/description —
    YouTube распознаёт формат сам, отдельного API-флага нет.
    """
    if not file_path or not _os.path.exists(file_path):
        raise RuntimeError(f"Файл для загрузки не найден: {file_path}")

    file_size = _os.path.getsize(file_path)
    if file_size <= 0:
        raise RuntimeError(f"Файл пустой: {file_path}")

    # нормализация privacy_status (безопасный дефолт private)
    privacy = (privacy_status or "private").strip().lower()
    if privacy not in ("public", "private", "unlisted"):
        privacy = "private"

    # YouTube лимит title = 100 символов; страхуемся тут тоже
    safe_title = (title or "").strip()[:100] or "Untitled"

    body = {
        "snippet": {
            "title": safe_title,
            "description": description or "",
            "tags": [t for t in (tags or []) if t][:500],  # YT: <=500 тегов
            "categoryId": str(category_id or "22"),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": bool(made_for_kids),
        },
    }

    init_url = (
        "https://www.googleapis.com/upload/youtube/v3/videos"
        "?uploadType=resumable&part=snippet,status"
    )
    init_headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
        # подсказываем Google размер и тип медиа для resumable-сессии
        "X-Upload-Content-Length": str(file_size),
        "X-Upload-Content-Type": "video/*",
    }

    # длинные таймауты: заливка большого видео может идти минутами
    upload_timeout = httpx.Timeout(connect=30.0, read=600.0, write=600.0, pool=30.0)

    async with httpx.AsyncClient(timeout=upload_timeout) as client:
        # --- ШАГ 1: инициализация resumable-сессии ---
        init_resp = await client.post(init_url, headers=init_headers, content=_json.dumps(body))
        if init_resp.status_code not in (200, 201):
            raise RuntimeError(
                f"YouTube upload init failed (HTTP {init_resp.status_code}): {init_resp.text[:500]}"
            )
        location = init_resp.headers.get("Location") or init_resp.headers.get("location")
        if not location:
            raise RuntimeError(
                "YouTube не вернул Location (upload URL) на init-запросе — "
                f"headers: {dict(init_resp.headers)}"
            )

        # --- ШАГ 2: заливка тела файла стримом на персональный URL ---
        put_headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "video/*",
            "Content-Length": str(file_size),
        }
        put_resp = await client.put(
            location,
            headers=put_headers,
            content=_file_chunks(file_path),  # async стрим-генератор (to_thread), не грузим в RAM
        )
        if put_resp.status_code not in (200, 201):
            raise RuntimeError(
                f"YouTube upload PUT failed (HTTP {put_resp.status_code}): {put_resp.text[:500]}"
            )

        # --- ШАГ 3: парсим videoId ---
        try:
            data = put_resp.json()
        except Exception:
            raise RuntimeError(f"YouTube вернул не-JSON после заливки: {put_resp.text[:500]}")

        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(f"YouTube upload error: {data['error']}")

        video_id = data.get("id")
        if not video_id:
            raise RuntimeError(f"YouTube не вернул video id: {data}")

    return {
        "video_id": video_id,
        "url": f"https://youtube.com/watch?v={video_id}",
        "raw": data,
    }
