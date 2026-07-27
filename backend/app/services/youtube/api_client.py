import httpx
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