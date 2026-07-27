from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.youtube_account import YouTubeAccount
from datetime import datetime
from typing import List, Optional

async def get_by_user_id(db: AsyncSession, user_id: int) -> List[YouTubeAccount]:
    result = await db.execute(select(YouTubeAccount).where(YouTubeAccount.user_id == user_id))
    return list(result.scalars().all())

async def upsert_account(
    db: AsyncSession,
    user_id: int,
    access_token: str,
    refresh_token: Optional[str] = None,
    expires_at: Optional[datetime] = None,
    channel_id: Optional[str] = None,
    channel_name: Optional[str] = None,
) -> YouTubeAccount:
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
    else:
        account = YouTubeAccount(
            user_id=user_id,
            channel_id=channel_id,
            channel_name=channel_name,
            access_token=access_token,
            refresh_token=refresh_token,
            token_expires_at=expires_at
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