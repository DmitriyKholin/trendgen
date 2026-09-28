import os
import jwt
import httpx
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Tuple
from urllib.parse import urlencode
from dotenv import load_dotenv

from app.core.security import SECRET_KEY, ALGORITHM

load_dotenv()

YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")
YOUTUBE_REDIRECT_URI = os.getenv("YOUTUBE_REDIRECT_URI", "https://trendgen.pro/api/youtube/oauth/callback")
FRONTEND_URL = os.getenv("FRONTEND_URL", "https://app.trendgen.pro")

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.upload"
]


def _require_google_config() -> None:
    if not YOUTUBE_CLIENT_ID or not YOUTUBE_CLIENT_SECRET:
        raise RuntimeError("YOUTUBE_CLIENT_ID или YOUTUBE_CLIENT_SECRET не заданы в .env")


def create_oauth_state(*, user_id: int, workspace_id: Optional[int] = None) -> str:
    """Подписанный state (CSRF + привязка к user/workspace). TTL 15 мин.

    Ф2.4: добавлен wid (workspace_id). Опционален для обратной совместимости.
    """
    payload = {
        "uid": user_id,
        "purpose": "yt_oauth",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    if workspace_id is not None:
        payload["wid"] = workspace_id
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def parse_oauth_state(state: str) -> Tuple[Optional[int], int]:
    """Вернуть (workspace_id, user_id).

    Ф2.4: обратная совместимость — если старый state без wid, workspace_id=None.
    """
    try:
        payload = jwt.decode(state, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as e:
        raise ValueError("OAuth state истёк — начни подключение заново") from e
    except jwt.InvalidTokenError as e:
        raise ValueError("Невалидный OAuth state") from e

    if payload.get("purpose") != "yt_oauth":
        raise ValueError("Неверный purpose в OAuth state")

    uid = payload.get("uid")
    if not isinstance(uid, int):
        raise ValueError("OAuth state без user_id")

    wid = payload.get("wid")
    if wid is not None and not isinstance(wid, int):
        wid = None
    return wid, uid


def build_authorize_url(state: str) -> str:
    _require_google_config()
    params = {
        "client_id": YOUTUBE_CLIENT_ID,
        "redirect_uri": YOUTUBE_REDIRECT_URI,
        "state": state,
        "scope": " ".join(YOUTUBE_SCOPES),
        "response_type": "code",
        "access_type": "offline",  # Обязательно для получения refresh_token
        "prompt": "consent",       # Заставляет Google всегда выдавать refresh_token
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def frontend_redirect(success: bool, **query: Any) -> str:
    q = {"yt_oauth": "1" if success else "0", **{k: str(v) for k, v in query.items() if v is not None}}
    return f"{FRONTEND_URL.rstrip('/')}/youtube?{urlencode(q)}"


async def exchange_code_for_tokens(code: str) -> dict[str, Any]:
    _require_google_config()
    url = "https://oauth2.googleapis.com/token"
    data = {
        "client_id": YOUTUBE_CLIENT_ID,
        "client_secret": YOUTUBE_CLIENT_SECRET,
        "redirect_uri": YOUTUBE_REDIRECT_URI,
        "grant_type": "authorization_code",
        "code": code,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, data=data)
        token_data = resp.json()
        if resp.status_code >= 400 or "access_token" not in token_data:
            raise RuntimeError(f"Google token exchange failed: {token_data}")
        return token_data


async def get_youtube_channel_info(access_token: str) -> dict[str, Any]:
    url = "https://www.googleapis.com/youtube/v3/channels"
    params = {
        "part": "snippet",
        "mine": "true"
    }
    headers = {
        "Authorization": f"Bearer {access_token}"
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json()

        if resp.status_code >= 400 or "items" not in data or not data["items"]:
            raise RuntimeError(f"YouTube channel info fetch failed (возможно нет канала на аккаунте): {data}")

        channel = data["items"][0]
        return {
            "channel_id": channel["id"],
            "channel_title": channel["snippet"]["title"],
            "profile_picture_url": channel["snippet"]["thumbnails"]["default"]["url"]
        }


async def refresh_access_token(refresh_token: str) -> dict[str, Any]:
    _require_google_config()
    url = "https://oauth2.googleapis.com/token"
    data = {
        "client_id": YOUTUBE_CLIENT_ID,
        "client_secret": YOUTUBE_CLIENT_SECRET,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, data=data)
        token_data = resp.json()
        if resp.status_code >= 400 or "access_token" not in token_data:
            raise RuntimeError(f"Google token refresh failed: {token_data}")
        return token_data
