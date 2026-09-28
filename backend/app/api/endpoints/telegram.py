"""
Роутер автопостинга в Telegram (Ф10.1, Bot API).

Все эндпоинты workspace-scoped: workspace_id приходит от клиента,
доступ проверяется через WorkspaceMember (паттерн из sources.py).
Токен бота НИКОГДА не возвращается наружу.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.database import get_db
from app.models.workspace import WorkspaceMember
from app.api.auth import get_current_user
from app.crud import crud_telegram_target as crud
from app.schemas.telegram_target import (
    TelegramTargetCreate,
    TelegramTargetUpdate,
    TelegramTargetOut,
    TelegramTargetValidateResult,
)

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


# ---------- VALIDATE (без сохранения) ----------
@router.post("/targets/validate", response_model=TelegramTargetValidateResult)
async def validate_target(
    payload: TelegramTargetCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Проверить bot_token + channel_ref через Bot API, ничего не сохраняя."""
    await _ensure_workspace_access(db, payload.workspace_id, current_user.id)
    res = await crud.validate_credentials(payload.bot_token, payload.channel_ref)
    return TelegramTargetValidateResult(**res)


# ---------- LIST ----------
@router.get("/targets", response_model=List[TelegramTargetOut])
async def list_targets(
    workspace_id: int = Query(..., description="ID воркспейса"),
    only_active: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    return await crud.list_targets(db, workspace_id, only_active=only_active)


# ---------- CREATE ----------
@router.post("/targets", response_model=TelegramTargetOut,
             status_code=status.HTTP_201_CREATED)
async def create_target(
    payload: TelegramTargetCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Создать таргет. Сначала валидируем креды, затем кэшируем имена."""
    await _ensure_workspace_access(db, payload.workspace_id, current_user.id)

    check = await crud.validate_credentials(payload.bot_token, payload.channel_ref)
    if not check["ok"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=check.get("error") or "Не удалось проверить креды Telegram",
        )

    return await crud.create_target(
        db,
        workspace_id=payload.workspace_id,
        title=payload.title,
        bot_token=payload.bot_token,
        channel_ref=payload.channel_ref,
        bot_username=check.get("bot_username"),
        channel_title=check.get("channel_title"),
        created_by_user_id=current_user.id,
    )


# ---------- UPDATE ----------
@router.patch("/targets/{target_id}", response_model=TelegramTargetOut)
async def update_target(
    target_id: int,
    payload: TelegramTargetUpdate,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Обновить таргет. Если меняется токен/канал — ре-валидируем и обновляем кэш имён."""
    await _ensure_workspace_access(db, workspace_id, current_user.id)

    existing = await crud.get_target(db, target_id, workspace_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Таргет не найден")

    bot_username = None
    channel_title = None

    # Ре-валидация нужна, если меняется токен ИЛИ канал.
    if payload.bot_token is not None or payload.channel_ref is not None:
        from app.crud.crud_telegram_target import decrypt_bot_token
        eff_token = payload.bot_token or decrypt_bot_token(existing)
        eff_channel = payload.channel_ref or existing.channel_ref
        check = await crud.validate_credentials(eff_token, eff_channel)
        if not check["ok"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=check.get("error") or "Не удалось проверить новые креды Telegram",
            )
        bot_username = check.get("bot_username")
        channel_title = check.get("channel_title")

    updated = await crud.update_target(
        db,
        target_id,
        workspace_id,
        title=payload.title,
        channel_ref=payload.channel_ref,
        bot_token=payload.bot_token,
        is_active=payload.is_active,
        bot_username=bot_username,
        channel_title=channel_title,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Таргет не найден")
    return updated


# ---------- DELETE ----------
@router.delete("/targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(
    target_id: int,
    workspace_id: int = Query(..., description="ID воркспейса"),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    await _ensure_workspace_access(db, workspace_id, current_user.id)
    ok = await crud.delete_target(db, target_id, workspace_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Таргет не найден")
    return None
