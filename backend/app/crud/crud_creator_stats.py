from typing import Optional

from sqlalchemy.future import select
from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.creator_stats import CreatorStats


async def list_by_workspace(
    db: AsyncSession,
    workspace_id: int,
    *,
    platform: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[CreatorStats]:
    """Список baseline авторов воркспейса, отсортированный по avg_views."""
    stmt = select(CreatorStats).where(CreatorStats.workspace_id == workspace_id)
    if platform:
        stmt = stmt.where(CreatorStats.platform == platform)
    stmt = stmt.order_by(desc(CreatorStats.avg_views)).limit(limit).offset(offset)
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def get_one(
    db: AsyncSession,
    workspace_id: int,
    platform: str,
    author_username: str,
) -> Optional[CreatorStats]:
    """Baseline конкретного автора (workspace+platform+author)."""
    stmt = select(CreatorStats).where(
        CreatorStats.workspace_id == workspace_id,
        CreatorStats.platform == platform,
        CreatorStats.author_username == author_username,
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()
