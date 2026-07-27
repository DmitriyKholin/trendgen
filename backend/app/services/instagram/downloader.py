import os
import re
import httpx
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

def extract_ig_shortcode(url: str) -> str:
    # Добавили 'reels' во множественном числе
    match = re.search(r"(?:p|reel|reels|tv)/([^/?#&]+)", url)
    if match:
        return match.group(1)
    
    # Резервный вариант: если это уже просто шорткод без домена
    clean_url = url.strip("/")
    if "/" not in clean_url and len(clean_url) == 11: # Обычно шорткоды IG состоят из 11 символов
        return clean_url
        
    return clean_url

def extract_yt_id(url: str) -> str:
    match = re.search(r"(?:v=|youtu\.be/|shorts/)([a-zA-Z0-9_-]{11})", url)
    return match.group(1) if match else url

async def fetch_from_rapidapi(endpoint: str, querystring: dict) -> Dict[str, Any]:
    api_key = os.getenv("RAPIDAPI_IG_DOWNLOADER_KEY")
    api_host = os.getenv("RAPIDAPI_IG_DOWNLOADER_HOST", "social-media-video-downloader.p.rapidapi.com")

    if not api_key:
        raise ValueError("RAPIDAPI_IG_DOWNLOADER_KEY не задан в .env")

    url = f"https://{api_host}{endpoint}"
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": api_host,
        "Content-Type": "application/json"
    }

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        response = await client.get(url, headers=headers, params=querystring)
        response.raise_for_status()
        return response.json()

def is_audio_url(url: str) -> bool:
    """Проверяет, не является ли ссылка чисто звуковой"""
    url_lower = str(url).lower()
    audio_keywords = [".mp3", ".m4a", ".aac", ".ogg", ".wav", "audio_only", "music_url", "bytestream"]
    return any(keyword in url_lower for keyword in audio_keywords)

def find_video_url_in_json(data: Any) -> Optional[str]:
    """Умный рекурсивный поиск ПРЯМОЙ ссылки на ВИДЕО (с фильтрацией аудиозаписей)"""
    if isinstance(data, dict):
        # 1. Instagram: ищем массив video_versions и берем самое высокое качество
        if "video_versions" in data and isinstance(data["video_versions"], list) and len(data["video_versions"]) > 0:
            versions = data["video_versions"]
            # Сортируем по ширине кадра (height/width), берем максимальное
            best_version = max(versions, key=lambda x: x.get("width", 0) if isinstance(x, dict) else 0)
            if isinstance(best_version, dict) and "url" in best_version and not is_audio_url(best_version["url"]):
                return best_version["url"]

        # 2. Прямые ключи видео для TikTok, YouTube и других видеохостингов
        priority_keys = ["video_url", "playAddr", "downloadAddr", "hd_url", "browser_download_url"]
        for key in priority_keys:
            if key in data:
                val = data[key]
                if isinstance(val, str) and ("http" in val) and not is_audio_url(val):
                    return val
                elif isinstance(val, list) and len(val) > 0 and isinstance(val[0], dict) and "url" in val[0]:
                    if not is_audio_url(val[0]["url"]):
                        return val[0]["url"]

        # 3. Обходим все остальные поля, НО ИГНОРИРУЕМ музыкальные блоки
        for k, v in data.items():
            if k.lower() in ["music", "audio", "music_info", "audio_info", "track", "sound", "clips_music_attribution_info"]:
                continue  # Пропускаем блоки с музыкой!
            result = find_video_url_in_json(v)
            if result:
                return result

    elif isinstance(data, list):
        for item in data:
            result = find_video_url_in_json(item)
            if result:
                return result

    return None

def extract_metrics_from_json(data: Any) -> Dict[str, int]:
    """Универсальный парсер метрик (views, likes, comments, etc.)"""
    metrics = {"views": 0, "likes": 0, "comments": 0, "shares": 0, "saves": 0}
    
    def _search_dict(d: dict):
        for k, v in d.items():
            if isinstance(v, dict):
                _search_dict(v)
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        _search_dict(item)
            elif isinstance(v, (int, float, str)):
                k_lower = k.lower()
                try:
                    val = int(v)
                    if "play" in k_lower or "view" in k_lower:
                        metrics["views"] = max(metrics["views"], val)
                    elif "like" in k_lower or "digg" in k_lower:
                        metrics["likes"] = max(metrics["likes"], val)
                    elif "comment" in k_lower:
                        metrics["comments"] = max(metrics["comments"], val)
                    elif "share" in k_lower:
                        metrics["shares"] = max(metrics["shares"], val)
                    elif "save" in k_lower or "collect" in k_lower:
                        metrics["saves"] = max(metrics["saves"], val)
                except (ValueError, TypeError):
                    pass
    
    if isinstance(data, dict):
        _search_dict(data)
        
    return metrics

async def get_universal_video_details(url: str, platform: str) -> Dict[str, Any]:
    """Определяет платформу и делает запрос к RapidAPI"""
    platform = platform.lower()
    raw_data = {}
    direct_url = None

    try:
        if platform == "instagram":
            shortcode = extract_ig_shortcode(url)
            raw_data = await fetch_from_rapidapi("/instagram/v3/media/post/details", {"renderableFormats": "720p,highres", "shortcode": shortcode})
        
        elif platform == "youtube":
            yt_id = extract_yt_id(url)
            raw_data = await fetch_from_rapidapi("/youtube/v3/video/details", {"videoId": yt_id})
        
        elif platform == "tiktok":
            raw_data = await fetch_from_rapidapi("/tiktok/v3/post/details", {"url": url})
        
        else:
            raise ValueError(f"Платформа {platform} пока не поддерживается API.")

        direct_url = find_video_url_in_json(raw_data)
        metrics = extract_metrics_from_json(raw_data)

    except Exception as e:
        logger.error(f"Ошибка RapidAPI для {platform}: {e}")
        raise ValueError(f"Не удалось получить данные {platform} через API: {str(e)}")

    return {
        "raw_data": raw_data,
        "direct_url": direct_url,
        "metrics": metrics
    }

async def get_instagram_video_details(url: str) -> Dict[str, Any]:
    res = await get_universal_video_details(url, "instagram")
    return res["raw_data"]