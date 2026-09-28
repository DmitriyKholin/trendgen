"""
Meta / Instagram OAuth (Facebook Login → Instagram Graph API).

Flow:
1) build_authorize_url(state)
2) exchange code → short-lived user token
3) exchange → long-lived user token
4) GET /me/accounts → pages + instagram_business_account
5) GET ig_user_id?fields=username,profile_picture_url,followers_count
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from dotenv import load_dotenv

from app.core.security import SECRET_KEY, ALGORITHM

load_dotenv()

META_APP_ID = os.getenv("META_APP_ID", "")
META_APP_SECRET = os.getenv("META_APP_SECRET", "")
META_REDIRECT_URI = os.getenv(
    "META_REDIRECT_URI",
    "http://localhost:8001/instagram/oauth/callback",
)
META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v21.0")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

# Permissions для чтения профиля + media + insights (ToDo 11.4)
OAUTH_SCOPES = [
    "pages_show_list",
    "pages_read_engagement",
    "instagram_basic",
    "instagram_content_publish",
    "instagram_manage_insights",
    "business_management",
]


def _require_meta_config() -> None:
    if not META_APP_ID or not META_APP_SECRET:
        raise RuntimeError(
            "META_APP_ID / META_APP_SECRET не заданы в .env"
        )


def create_oauth_state(*, workspace_id: int, user_id: int) -> str:
    """Подписанный state (CSRF + привязка к workspace/user). TTL 15 мин."""
    payload = {
        "wid": workspace_id,
        "uid": user_id,
        "purpose": "ig_oauth",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def parse_oauth_state(state: str) -> tuple[int, int]:
    try:
        payload = jwt.decode(state, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as e:
        raise ValueError("OAuth state истёк — начни подключение заново") from e
    except jwt.InvalidTokenError as e:
        raise ValueError("Невалидный OAuth state") from e

    if payload.get("purpose") != "ig_oauth":
        raise ValueError("Неверный purpose в OAuth state")
    wid = payload.get("wid")
    uid = payload.get("uid")
    if not isinstance(wid, int) or not isinstance(uid, int):
        raise ValueError("OAuth state без workspace/user")
    return wid, uid


def build_authorize_url(state: str) -> str:
    _require_meta_config()
    params = {
        "client_id": META_APP_ID,
        "redirect_uri": META_REDIRECT_URI,
        "state": state,
        "scope": ",".join(OAUTH_SCOPES),
        "response_type": "code",
    }
    return (
        f"https://www.facebook.com/{META_GRAPH_VERSION}/dialog/oauth?"
        + urlencode(params)
    )


def frontend_redirect(success: bool, **query: Any) -> str:
    q = {"ig_oauth": "1" if success else "0", **{k: str(v) for k, v in query.items() if v is not None}}
    return f"{FRONTEND_URL.rstrip('/')}/instagram?{urlencode(q)}"


async def exchange_code_for_short_token(code: str) -> dict[str, Any]:
    _require_meta_config()
    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/oauth/access_token"
    params = {
        "client_id": META_APP_ID,
        "client_secret": META_APP_SECRET,
        "redirect_uri": META_REDIRECT_URI,
        "code": code,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=params)
        data = resp.json()
        if resp.status_code >= 400 or "access_token" not in data:
            raise RuntimeError(f"Meta code exchange failed: {data}")
        return data


async def exchange_for_long_lived_token(short_token: str) -> dict[str, Any]:
    _require_meta_config()
    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/oauth/access_token"
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": META_APP_ID,
        "client_secret": META_APP_SECRET,
        "fb_exchange_token": short_token,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=params)
        data = resp.json()
        if resp.status_code >= 400 or "access_token" not in data:
            raise RuntimeError(f"Meta long-lived exchange failed: {data}")
        return data


async def graph_get(
    path: str,
    access_token: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/{path.lstrip('/')}"
    q = dict(params or {})
    q["access_token"] = access_token
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, params=q)
        data = resp.json()
        if resp.status_code >= 400 or (isinstance(data, dict) and data.get("error")):
            raise RuntimeError(f"Graph GET {path} failed: {data}")
        return data


async def resolve_instagram_business_account(
    user_access_token: str,
) -> dict[str, Any]:
    """
    Находит первую Page с Instagram Business Account.
    Возвращает dict:
      ig_user_id, username, page_id, page_name,
      profile_picture_url, followers_count, page_access_token
    """
    pages = await graph_get(
        "me/accounts",
        user_access_token,
        {
            "fields": "id,name,access_token,instagram_business_account{id,username,profile_picture_url,followers_count}",
        },
    )
    data = pages.get("data") or []
    if not data:
        raise ValueError(
            "У Facebook-пользователя нет Pages. "
            "Нужна Facebook Page + привязанный Instagram Business/Creator."
        )

    for page in data:
        ig = page.get("instagram_business_account") or {}
        ig_id = ig.get("id")
        if not ig_id:
            continue
        return {
            "ig_user_id": str(ig_id),
            "username": ig.get("username"),
            "page_id": str(page.get("id")) if page.get("id") else None,
            "page_name": page.get("name"),
            "profile_picture_url": ig.get("profile_picture_url"),
            "followers_count": ig.get("followers_count"),
            # Page token часто удобнее для IG media/insights
            "page_access_token": page.get("access_token") or user_access_token,
        }

    raise ValueError(
        "Не найден Instagram Business Account на Pages. "
        "В Instagram: Professional account + Link to Facebook Page."
    )


def token_expires_at(expires_in: int | None) -> datetime | None:
    if not expires_in:
        # long-lived обычно ~60 дней; если Meta не прислала — ставим 55
        return datetime.now(timezone.utc) + timedelta(days=55)
    return datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))