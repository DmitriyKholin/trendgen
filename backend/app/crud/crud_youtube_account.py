from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.youtube_account import YouTubeAccount
from datetime import datetime
from typing import List, Optional


async def get_by_user_id(db: AsyncSession, user_id: int) -> List[YouTubeAccount]:
    result = await db.execute(select(YouTubeAccount).where(YouTubeAccount.user_id == user_id))
    return list(result.scalars().all())


# --- Ф2.4: доступ по воркспейсу (для резолвера таргетов и паблишера) ---
async def get_account_by_workspace(
    db: AsyncSession, account_id: int, workspace_id: int
) -> Optional[YouTubeAccount]:
    result = await db.execute(
        select(YouTubeAccount).where(
            YouTubeAccount.id == account_id,
            YouTubeAccount.workspace_id == workspace_id,
        )
    )
    return result.scalar_one_or_none()


async def list_by_workspace(
    db: AsyncSession, workspace_id: int
) -> List[YouTubeAccount]:
    result = await db.execute(
        select(YouTubeAccount)
        .where(YouTubeAccount.workspace_id == workspace_id)
        .order_by(YouTubeAccount.id.desc())
    )
    return list(result.scalars().all())


async def upsert_account(
    db: AsyncSession,
    user_id: int,
    access_token: str,
    refresh_token: Optional[str] = None,
    expires_at: Optional[datetime] = None,
    channel_id: Optional[str] = None,
    channel_name: Optional[str] = None,
    workspace_id: Optional[int] = None,  # Ф2.4: пишем при подключении из OAuth
) -> YouTubeAccount:
    # Ф2.7: ищем по channel_id (он unique в БД) — это даёт N каналов на воркспейс
    # и безопасно для рефреша: ensure_valid_token() тоже передаёт channel_id той же записи.
    # Fallback на user_id — только если channel_id почему-то не передан (защита от дублей).
    account = None
    if channel_id:
        result = await db.execute(
            select(YouTubeAccount).where(YouTubeAccount.channel_id == channel_id)
        )
        account = result.scalar_one_or_none()
    if account is None:
        result = await db.execute(
            select(YouTubeAccount).where(YouTubeAccount.user_id == user_id)
        )
        account = result.scalar_one_or_none()

    if account:
        account.access_token = access_token
        if refresh_token:
            account.refresh_token = refresh_token
        if expires_at:
            account.token_expires_at = expires_at
        if channel_id:
            account.channel_id = channel_id
        if channel_name:
            account.channel_name = channel_name
        # ВАЖНО: проставляем workspace_id ТОЛЬКО если передан.
        # ensure_valid_token() зовёт upsert без workspace_id — не затираем!
        if workspace_id is not None:
            account.workspace_id = workspace_id
    else:
        account = YouTubeAccount(
            user_id=user_id,
            workspace_id=workspace_id,
            channel_id=channel_id,
            channel_name=channel_name,
            access_token=access_token,
            refresh_token=refresh_token,
            token_expires_at=expires_at,
        )
        db.add(account)

    await db.commit()
    await db.refresh(account)
    return account


async def delete_account(db: AsyncSession, account_id: int, user_id: int) -> bool:
    result = await db.execute(
        select(YouTubeAccount).where(YouTubeAccount.id == account_id, YouTubeAccount.user_id == user_id)
    )
    account = result.scalar_one_or_none()
    if account:
        await db.delete(account)
        await db.commit()
        return True
    return False


async def get_account(db: AsyncSession, account_id: int, user_id: int) -> Optional[YouTubeAccount]:
    result = await db.execute(
        select(YouTubeAccount).where(
            YouTubeAccount.id == account_id,
            YouTubeAccount.user_id == user_id
        )
    )
    return result.scalar_one_or_none()
