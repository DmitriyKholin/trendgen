from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from pydantic import BaseModel

from app.api.auth import get_current_user
from app.crud import crud_instagram_account, crud_instagram_media
from app.db.database import get_db
from app.models.workspace import WorkspaceMember
from app.schemas.instagram import (
    InstagramAccountResponse,
    InstagramOAuthStartResponse,
    InstagramMediaListResponse,
    InstagramSyncEnqueueResponse,
    InstagramSyncStatusResponse,
    InstagramBenchmarksResponse,
    HashtagSearchResponse,
    HashtagLimitInfo,
    HashtagLimitResponse,
)
from app.services.instagram import oauth as ig_oauth
from app.core.worker import sync_instagram_media_task
# Импорт нашего нового сервиса-загрузчика
from app.services.instagram.downloader import get_instagram_video_details
from app.services.instagram.media import search_hashtag_top_media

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


@router.get("/oauth/start", response_model=InstagramOAuthStartResponse)
async def oauth_start(
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Вернуть URL Facebook OAuth. Фронт делает window.location = authorize_url.
    """
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    try:
        state = ig_oauth.create_oauth_state(
            workspace_id=workspace_id,
            user_id=current_user.id,
        )
        url = ig_oauth.build_authorize_url(state)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return InstagramOAuthStartResponse(
        authorize_url=url,
        workspace_id=workspace_id,
    )


@router.get("/oauth/callback")
async def oauth_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Redirect URI для Meta. Без JWT — workspace/user из signed state.
    После успеха → FRONTEND_URL/instagram?ig_oauth=1&username=...
    """
    if error:
        return RedirectResponse(
            ig_oauth.frontend_redirect(
                False,
                error=error,
                error_description=error_description or "",
            ),
            status_code=302,
        )

    if not code or not state:
        return RedirectResponse(
            ig_oauth.frontend_redirect(
                False, error="missing_code_or_state"
            ),
            status_code=302,
        )

    try:
        workspace_id, user_id = ig_oauth.parse_oauth_state(state)
    except ValueError as e:
        return RedirectResponse(
            ig_oauth.frontend_redirect(False, error=str(e)),
            status_code=302,
        )

    result = await db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not result.scalar_one_or_none():
        return RedirectResponse(
            ig_oauth.frontend_redirect(False, error="no_workspace_access"),
            status_code=302,
        )

    try:
        short = await ig_oauth.exchange_code_for_short_token(code)
        short_token = short["access_token"]

        long = await ig_oauth.exchange_for_long_lived_token(short_token)
        long_token = long["access_token"]
        expires_at = ig_oauth.token_expires_at(long.get("expires_in"))

        ig_info = await ig_oauth.resolve_instagram_business_account(long_token)
        store_token = ig_info.get("page_access_token") or long_token

        account = await crud_instagram_account.upsert_account(
            db,
            workspace_id=workspace_id,
            connected_by_user_id=user_id,
            ig_user_id=ig_info["ig_user_id"],
            username=ig_info.get("username"),
            page_id=ig_info.get("page_id"),
            page_name=ig_info.get("page_name"),
            access_token=store_token,
            expires_at=expires_at,
            permissions=list(ig_oauth.OAUTH_SCOPES),
            profile_picture_url=ig_info.get("profile_picture_url"),
            followers_count=ig_info.get("followers_count"),
        )
    except ValueError as e:
        return RedirectResponse(
            ig_oauth.frontend_redirect(False, error=str(e)),
            status_code=302,
        )
    except Exception as e:
        return RedirectResponse(
            ig_oauth.frontend_redirect(
                False, error="oauth_failed", error_description=str(e)[:300]
            ),
            status_code=302,
        )

    return RedirectResponse(
        ig_oauth.frontend_redirect(
            True,
            account_id=account.id,
            username=account.username or "",
        ),
        status_code=302,
    )


@router.get("/accounts", response_model=list[InstagramAccountResponse])
async def list_accounts(
    workspace_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await crud_instagram_account.list_by_workspace(db, workspace_id)


@router.delete(
    "/accounts/{account_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def disconnect_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)
    await crud_instagram_account.deactivate(db, account)
    return None


# ---------- ToDo 11.4: sync reels / media ----------

@router.post(
    "/accounts/{account_id}/sync",
    response_model=InstagramSyncEnqueueResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def sync_account_media_endpoint(
    account_id: int,
    max_items: int = Query(50, ge=1, le=200),
    only_reels: bool = Query(False, description="Только media_product_type=REELS"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account or not account.is_active:
        raise HTTPException(status_code=404, detail="Аккаунт не найден или отключён")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)

    try:
        task = await sync_instagram_media_task.kiq(
            account_id,
            max_items=max_items,
            only_reels=only_reels,
        )
        task_id = getattr(task, "task_id", None) or str(
            getattr(task, "task_id", "") or ""
        )
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Очередь недоступна (Redis/worker): {e}",
        )

    return InstagramSyncEnqueueResponse(
        account_id=account_id,
        status="queued",
        message="Синхронизация поставлена в очередь",
        task_id=task_id or None,
    )


@router.get(
    "/accounts/{account_id}/sync-status",
    response_model=InstagramSyncStatusResponse,
)
async def sync_status(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)
    count = await crud_instagram_media.count_by_account(db, account_id)
    return InstagramSyncStatusResponse(
        account_id=account_id,
        last_synced_at=account.last_synced_at,
        media_count=count,
    )


@router.get(
    "/accounts/{account_id}/media",
    response_model=InstagramMediaListResponse,
)
async def list_account_media(
    account_id: int,
    product_type: str | None = Query(None, description="REELS / FEED / ..."),
    media_type: str | None = Query(None, description="VIDEO / IMAGE / ..."),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)

    items, total = await crud_instagram_media.list_by_account(
        db,
        instagram_account_id=account_id,
        product_type=product_type,
        media_type=media_type,
        limit=limit,
        offset=offset,
    )
    return InstagramMediaListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/media",
    response_model=InstagramMediaListResponse,
)
async def list_workspace_media(
    workspace_id: int = Query(...),
    product_type: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    items, total = await crud_instagram_media.list_by_workspace(
        db,
        workspace_id=workspace_id,
        product_type=product_type,
        limit=limit,
        offset=offset,
    )
    return InstagramMediaListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


# ---------- ToDo 12.2: internal benchmarks ----------

@router.get(
    "/accounts/{account_id}/benchmarks",
    response_model=InstagramBenchmarksResponse,
)
async def get_account_benchmarks(
    account_id: int,
    product_type: str | None = Query(
        "REELS", description="REELS / FEED / null=все"
    ),
    days: int | None = Query(
        None, ge=1, le=365, description="Только media за N дней"
    ),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Аккаунт не найден")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)

    pt = product_type
    if pt is not None and pt.strip().lower() in ("", "all", "none", "*"):
        pt = None

    stats = await crud_instagram_media.calculate_benchmarks(
        db,
        workspace_id=account.workspace_id,
        instagram_account_id=account_id,
        product_type=pt,
        days=days,
    )

    return InstagramBenchmarksResponse(
        workspace_id=account.workspace_id,
        instagram_account_id=account_id,
        username=account.username,
        product_type=pt,
        days=days,
        followers_count=account.followers_count,
        **stats,
        message=(
            f"Бенчмарки по {stats['media_count']} media"
            if stats["media_count"]
            else "Нет media для расчёта — сначала сделай sync"
        ),
    )


@router.get(
    "/benchmarks",
    response_model=InstagramBenchmarksResponse,
)
async def get_workspace_benchmarks(
    workspace_id: int = Query(...),
    product_type: str | None = Query("REELS"),
    days: int | None = Query(None, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    pt = product_type
    if pt is not None and pt.strip().lower() in ("", "all", "none", "*"):
        pt = None

    stats = await crud_instagram_media.calculate_benchmarks(
        db,
        workspace_id=workspace_id,
        instagram_account_id=None,
        product_type=pt,
        days=days,
    )

    return InstagramBenchmarksResponse(
        workspace_id=workspace_id,
        instagram_account_id=None,
        username=None,
        product_type=pt,
        days=days,
        followers_count=None,
        **stats,
        message=(
            f"Бенчмарки воркспейса по {stats['media_count']} media"
            if stats["media_count"]
            else "Нет media для расчёта"
        ),
    )


# ---------- Trendwatching: Download external Reels ----------

class DownloadRequest(BaseModel):
    url: str

@router.post("/download-info")
async def get_download_info(
    request: DownloadRequest,
    current_user=Depends(get_current_user),
):
    """
    Эндпоинт для трендвотчинга.
    Принимает публичную ссылку на Reel и возвращает данные RapidAPI
    ТОЛЬКО для скачивания видео (прямая ссылка на файл).
    Метрики отсюда НЕ берутся — они идут из RSS/официальных API.
    """
    try:
        data = await get_instagram_video_details(request.url)
        return {"status": "success", "data": data}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail="Внутренняя ошибка сервера")

# ---------- Шаг 2.4: Instagram Hashtag Search ----------

@router.get(
    "/accounts/{account_id}/hashtag-limit",
    response_model=HashtagLimitResponse,
)
async def hashtag_limit_status(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Текущее состояние лимита хэштегов (30 уникальных / 7 дней)."""
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account or not account.is_active:
        raise HTTPException(status_code=404, detail="Аккаунт не найден или отключён")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)

    status_obj = await ig_hashtag_limit.get_status(account.ig_user_id)
    return HashtagLimitResponse(
        account_id=account_id,
        ig_user_id=account.ig_user_id,
        limit_info=HashtagLimitInfo(**status_obj.as_dict()),
    )


@router.get(
    "/accounts/{account_id}/hashtag-search",
    response_model=HashtagSearchResponse,
)
async def hashtag_search(
    account_id: int,
    hashtag: str = Query(..., min_length=1, description="Имя хэштега (без #)"),
    edge: str = Query("top_media", description="top_media | recent_media"),
    limit: int = Query(25, ge=1, le=50),
    after: str | None = Query(None, description="Курсор пагинации"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Легальный поиск топ/свежих медиа по хэштегу через свой IG Business-аккаунт.
    Meta лимит: 30 уникальных хэштегов на 7 дней на пользователя.
    Повтор того же тега (в окне 7 дней) квоту НЕ тратит.
    Пагинация (after) по уже известному тегу — тоже квоту не тратит.
    """
    account = await crud_instagram_account.get_by_id(db, account_id)
    if not account or not account.is_active:
        raise HTTPException(status_code=404, detail="Аккаунт не найден или отключён")
    await _ensure_workspace_access(db, account.workspace_id, current_user.id)

    if edge not in ("top_media", "recent_media"):
        edge = "top_media"

    tag_norm = (hashtag or "").strip().lstrip("#").lower()
    if not tag_norm:
        raise HTTPException(status_code=400, detail="Пустой хэштег")

    # 1) проверка лимита ДО обращения к Graph API
    allowed, pre_status = await ig_hashtag_limit.check_allowed(
        account.ig_user_id, tag_norm
    )
    was_cached = await ig_hashtag_limit.is_known_tag(account.ig_user_id, tag_norm)

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Лимит Instagram исчерпан: {pre_status.used}/{pre_status.limit} "
                f"уникальных хэштегов за {pre_status.window_days} дней. "
                "Повторяйте уже искомые теги или подождите освобождения слота."
            ),
        )

    # 2) сам запрос в Graph API
    try:
        result = await search_hashtag_top_media(
            account,
            hashtag=tag_norm,
            edge=edge,
            limit=limit,
            after=after,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Ошибка Instagram Graph API: {str(e)[:300]}",
        )

    # 3) регистрируем тег в окне ТОЛЬКО если Graph реально его нашёл и это новый тег
    if result.get("hashtag_id") and not was_cached:
        limit_status = await ig_hashtag_limit.register_tag(
            account.ig_user_id, tag_norm
        )
    else:
        limit_status = pre_status

    msg = "ok"
    if not result.get("hashtag_id"):
        msg = f"Хэштег #{result.get('hashtag')} не найден в Instagram"
    elif not result.get("items"):
        msg = "Медиа по хэштегу не найдено"

    return HashtagSearchResponse(
        **result,
        was_cached_tag=was_cached,
        limit_info=HashtagLimitInfo(**limit_status.as_dict()),
        message=msg,
    )
