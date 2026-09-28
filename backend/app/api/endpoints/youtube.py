from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List
from datetime import datetime, timedelta, timezone

from app.api.auth import get_current_user
from app.crud import crud_youtube_account
from app.db.database import get_db
from app.models.workspace import WorkspaceMember
from app.schemas.youtube import (
    YouTubeAccountResponse,
    YouTubeOAuthStartResponse,
    YouTubeAnalyticsResponse,
    YouTubeChannelStats,
    YouTubeVideoStat,
)
from app.services.youtube import oauth as yt_oauth
from app.services.youtube import api_client as yt_api

router = APIRouter()


async def _ensure_workspace_access(
    db: AsyncSession, workspace_id: int, user_id: int
) -> None:
    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Нет доступа к воркспейсу")


@router.get("/oauth/start", response_model=YouTubeOAuthStartResponse)
async def oauth_start(
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Возвращает URL для перехода на страницу авторизации Google."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    try:
        state = yt_oauth.create_oauth_state(
            user_id=current_user.id,
            workspace_id=workspace_id,
        )
        url = yt_oauth.build_authorize_url(state)
        return YouTubeOAuthStartResponse(authorize_url=url)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/oauth/callback")
async def oauth_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db)
):
    """Принимает редирект от Google, сохраняет токены и отправляет на фронт."""
    if error:
        return RedirectResponse(yt_oauth.frontend_redirect(False, error=error), status_code=302)

    if not code or not state:
        return RedirectResponse(yt_oauth.frontend_redirect(False, error="missing_code_or_state"), status_code=302)

    try:
        workspace_id, user_id = yt_oauth.parse_oauth_state(state)
    except ValueError as e:
        return RedirectResponse(yt_oauth.frontend_redirect(False, error=str(e)), status_code=302)

    # Если state нёс wid — проверим доступ (новый flow). Старый state без wid — пропускаем проверку.
    if workspace_id is not None:
        result = await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
        if not result.scalar_one_or_none():
            return RedirectResponse(
                yt_oauth.frontend_redirect(False, error="no_workspace_access"),
                status_code=302,
            )

    try:
        token_data = await yt_oauth.exchange_code_for_tokens(code)
        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")  # Может быть None
        expires_in = token_data.get("expires_in", 3599)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        channel_info = await yt_oauth.get_youtube_channel_info(access_token)

        account = await crud_youtube_account.upsert_account(
            db,
            user_id=user_id,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            channel_id=channel_info["channel_id"],
            channel_name=channel_info["channel_title"],
            workspace_id=workspace_id,  # Ф2.4: привязка к воркспейсу
        )
    except Exception as e:
        return RedirectResponse(
            yt_oauth.frontend_redirect(False, error="oauth_failed", error_description=str(e)[:300]),
            status_code=302
        )

    return RedirectResponse(
        yt_oauth.frontend_redirect(True, channel_name=account.channel_name),
        status_code=302
    )


@router.get("/accounts", response_model=List[YouTubeAccountResponse])
async def list_accounts(
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Ф2.7: список YouTube каналов ВОРКСПЕЙСА (как Instagram). N каналов на воркспейс."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await crud_youtube_account.list_by_workspace(db, workspace_id)


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Отключает YouTube аккаунт."""
    success = await crud_youtube_account.delete_account(db, account_id, current_user.id)
    if not success:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    return None


@router.get("/accounts/{account_id}/analytics", response_model=YouTubeAnalyticsResponse)
async def get_youtube_analytics(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Получает статистику канала и список последних видео (боевой эндпоинт)."""
    account = await crud_youtube_account.get_account(db, account_id, current_user.id)
    if not account or not account.channel_id:
        raise HTTPException(status_code=404, detail="YouTube аккаунт не найден")

    try:
        valid_access_token = await yt_api.ensure_valid_token(db, account)

        channel_stats_raw = await yt_api.get_channel_stats(valid_access_token, account.channel_id)
        recent_videos_raw = await yt_api.get_recent_videos(valid_access_token, account.channel_id)

        channel_stats = YouTubeChannelStats(
            viewCount=channel_stats_raw.get("viewCount", "0"),
            subscriberCount=channel_stats_raw.get("subscriberCount", "0"),
            videoCount=channel_stats_raw.get("videoCount", "0"),
        )

        recent_videos = []
        for v in recent_videos_raw:
            snippet = v.get("snippet", {})
            stats = v.get("statistics", {})
            recent_videos.append(YouTubeVideoStat(
                id=v.get("id"),
                title=snippet.get("title", ""),
                published_at=snippet.get("publishedAt", ""),
                thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
                view_count=stats.get("viewCount", "0"),
                like_count=stats.get("likeCount", "0"),
                comment_count=stats.get("commentCount", "0"),
            ))

        return YouTubeAnalyticsResponse(
            channel_stats=channel_stats,
            recent_videos=recent_videos
        )

    except ValueError as ve:
        raise HTTPException(status_code=401, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка при работе с YouTube API: {str(e)}")
