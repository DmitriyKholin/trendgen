from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.token_crypto import decrypt_token, encrypt_token
from app.models.instagram_account import InstagramAccount


async def get_by_id(
    db: AsyncSession, account_id: int
) -> Optional[InstagramAccount]:
    res = await db.execute(
        select(InstagramAccount).where(InstagramAccount.id == account_id)
    )
    return res.scalar_one_or_none()


async def list_by_workspace(
    db: AsyncSession,
    workspace_id: int,
    *,
    active_only: bool = True,
) -> List[InstagramAccount]:
    q = select(InstagramAccount).where(
        InstagramAccount.workspace_id == workspace_id
    )
    if active_only:
        q = q.where(InstagramAccount.is_active.is_(True))
    q = q.order_by(InstagramAccount.id.desc())
    res = await db.execute(q)
    return list(res.scalars().all())


async def get_by_workspace_and_ig_user(
    db: AsyncSession,
    workspace_id: int,
    ig_user_id: str,
) -> Optional[InstagramAccount]:
    res = await db.execute(
        select(InstagramAccount).where(
            InstagramAccount.workspace_id == workspace_id,
            InstagramAccount.ig_user_id == ig_user_id,
        )
    )
    return res.scalar_one_or_none()


async def upsert_account(
    db: AsyncSession,
    *,
    workspace_id: int,
    connected_by_user_id: int | None,
    ig_user_id: str,
    username: str | None,
    page_id: str | None,
    page_name: str | None,
    access_token: str,
    expires_at: datetime | None,
    permissions: list[str] | None,
    profile_picture_url: str | None = None,
    followers_count: int | None = None,
) -> InstagramAccount:
    existing = await get_by_workspace_and_ig_user(db, workspace_id, ig_user_id)
    encrypted = encrypt_token(access_token)

    if existing:
        existing.username = username or existing.username
        existing.page_id = page_id or existing.page_id
        existing.page_name = page_name or existing.page_name
        existing.access_token_encrypted = encrypted
        existing.expires_at = expires_at
        existing.permissions = permissions
        existing.profile_picture_url = profile_picture_url or existing.profile_picture_url
        if followers_count is not None:
            existing.followers_count = followers_count
        existing.is_active = True
        existing.connected_by_user_id = connected_by_user_id
        db.add(existing)
        await db.commit()
        await db.refresh(existing)
        return existing

    obj = InstagramAccount(
        workspace_id=workspace_id,
        connected_by_user_id=connected_by_user_id,
        ig_user_id=ig_user_id,
        username=username,
        page_id=page_id,
        page_name=page_name,
        access_token_encrypted=encrypted,
        token_type="bearer",
        expires_at=expires_at,
        permissions=permissions,
        profile_picture_url=profile_picture_url,
        followers_count=followers_count,
        is_active=True,
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj


async def deactivate(
    db: AsyncSession, account: InstagramAccount
) -> InstagramAccount:
    account.is_active = False
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


def get_plain_token(account: InstagramAccount) -> str:
    """Расшифровать token для вызовов Graph API. Не логировать!"""
    return decrypt_token(account.access_token_encrypted)