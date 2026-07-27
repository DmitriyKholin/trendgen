from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.source import Source, SourceAccount, SourceSchedule
from app.schemas.source import (
    SourceCreate,
    SourceUpdate,
    SourceAccountCreate,
    SourceAccountUpdate,
    SourceScheduleCreate,
    SourceScheduleUpdate,
)


# ---------------------------------------------------------------------------
# Source
# ---------------------------------------------------------------------------
async def create_source(db: AsyncSession, obj_in: SourceCreate) -> Source:
    db_obj = Source(
        workspace_id=obj_in.workspace_id,
        source_type=obj_in.source_type,
        title=obj_in.title,
        query=obj_in.query,
        url=obj_in.url,
        config=obj_in.config,
        is_active=obj_in.is_active,
        status="active" if obj_in.is_active else "paused",
    )
    db.add(db_obj)
    await db.flush()  # получаем db_obj.id до создания расписания

    # Если передали расписание — создаём вместе с источником
    if obj_in.schedule is not None:
        schedule = SourceSchedule(
            source_id=db_obj.id,
            interval_minutes=obj_in.schedule.interval_minutes,
            cron=obj_in.schedule.cron,
            is_enabled=obj_in.schedule.is_enabled,
        )
        db.add(schedule)

    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def get_source(db: AsyncSession, source_id: int) -> Optional[Source]:
    result = await db.execute(select(Source).where(Source.id == source_id))
    return result.scalar_one_or_none()


async def get_source_detail(db: AsyncSession, source_id: int) -> Optional[Source]:
    """Источник с подгруженными аккаунтами и расписаниями."""
    q = (
        select(Source)
        .where(Source.id == source_id)
        .options(
            selectinload(Source.accounts),
            selectinload(Source.schedules),
        )
    )
    result = await db.execute(q)
    return result.scalar_one_or_none()


async def list_sources(
    db: AsyncSession,
    *,
    workspace_id: int,
    source_type: Optional[str] = None,
    status: Optional[str] = None,
    is_active: Optional[bool] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Source], int]:
    """Список источников воркспейса с фильтрами. Возвращает (items, total)."""
    filters = [Source.workspace_id == workspace_id]

    if source_type:
        filters.append(Source.source_type == source_type)

    if status:
        filters.append(Source.status == status)

    if is_active is not None:
        filters.append(Source.is_active == is_active)

    count_q = select(func.count()).select_from(Source).where(and_(*filters))
    total = int((await db.execute(count_q)).scalar_one())

    sort_map = {
        "created_at": Source.created_at,
        "updated_at": Source.updated_at,
        "title": Source.title,
        "status": Source.status,
        "last_checked_at": Source.last_checked_at,
    }
    sort_col = sort_map.get(sort_by, Source.created_at)

    if sort_order.lower() == "asc":
        order_expr = sort_col.asc().nulls_last()
    else:
        order_expr = sort_col.desc().nulls_last()

    q = (
        select(Source)
        .where(and_(*filters))
        .order_by(order_expr)
        .limit(min(max(limit, 1), 200))
        .offset(max(offset, 0))
    )
    result = await db.execute(q)
    items = list(result.scalars().all())
    return items, total


async def update_source(
    db: AsyncSession,
    source: Source,
    obj_in: SourceUpdate,
) -> Source:
    data = obj_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(source, field, value)

    # Синхронизируем status с is_active, если поменяли is_active, но не задали status явно
    if "is_active" in data and "status" not in data:
        source.status = "active" if source.is_active else "paused"

    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


async def update_source_status(
    db: AsyncSession,
    source: Source,
    status: str,
) -> Source:
    source.status = status
    source.is_active = status == "active"
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


async def set_source_error(
    db: AsyncSession,
    source: Source,
    error: str,
) -> Source:
    """Проставить статус error и текст ошибки (для воркеров)."""
    source.status = "error"
    source.last_error = error
    source.last_checked_at = datetime.now(timezone.utc)
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


async def mark_source_checked(
    db: AsyncSession,
    source: Source,
) -> Source:
    """Отметить успешную проверку источника (для воркеров)."""
    source.last_checked_at = datetime.now(timezone.utc)
    source.last_error = None
    if source.status == "error":
        source.status = "active" if source.is_active else "paused"
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


async def delete_source(db: AsyncSession, source: Source) -> None:
    await db.delete(source)  # каскад удалит accounts и schedules (ondelete=CASCADE)
    await db.commit()


# ---------------------------------------------------------------------------
# SourceAccount
# ---------------------------------------------------------------------------
async def create_source_account(
    db: AsyncSession,
    source_id: int,
    obj_in: SourceAccountCreate,
) -> SourceAccount:
    db_obj = SourceAccount(
        source_id=source_id,
        platform=obj_in.platform,
        external_id=obj_in.external_id,
        username=obj_in.username,
        meta=obj_in.meta,
        is_active=obj_in.is_active,
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def get_source_account(
    db: AsyncSession,
    account_id: int,
) -> Optional[SourceAccount]:
    result = await db.execute(
        select(SourceAccount).where(SourceAccount.id == account_id)
    )
    return result.scalar_one_or_none()


async def list_source_accounts(
    db: AsyncSession,
    source_id: int,
) -> list[SourceAccount]:
    result = await db.execute(
        select(SourceAccount)
        .where(SourceAccount.source_id == source_id)
        .order_by(SourceAccount.created_at.desc())
    )
    return list(result.scalars().all())


async def update_source_account(
    db: AsyncSession,
    account: SourceAccount,
    obj_in: SourceAccountUpdate,
) -> SourceAccount:
    data = obj_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(account, field, value)
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


async def delete_source_account(db: AsyncSession, account: SourceAccount) -> None:
    await db.delete(account)
    await db.commit()


# ---------------------------------------------------------------------------
# SourceSchedule
# ---------------------------------------------------------------------------
async def create_source_schedule(
    db: AsyncSession,
    source_id: int,
    obj_in: SourceScheduleCreate,
) -> SourceSchedule:
    db_obj = SourceSchedule(
        source_id=source_id,
        interval_minutes=obj_in.interval_minutes,
        cron=obj_in.cron,
        is_enabled=obj_in.is_enabled,
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def get_source_schedule(
    db: AsyncSession,
    schedule_id: int,
) -> Optional[SourceSchedule]:
    result = await db.execute(
        select(SourceSchedule).where(SourceSchedule.id == schedule_id)
    )
    return result.scalar_one_or_none()


async def list_source_schedules(
    db: AsyncSession,
    source_id: int,
) -> list[SourceSchedule]:
    result = await db.execute(
        select(SourceSchedule)
        .where(SourceSchedule.source_id == source_id)
        .order_by(SourceSchedule.created_at.desc())
    )
    return list(result.scalars().all())


async def update_source_schedule(
    db: AsyncSession,
    schedule: SourceSchedule,
    obj_in: SourceScheduleUpdate,
) -> SourceSchedule:
    data = obj_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(schedule, field, value)
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return schedule


async def delete_source_schedule(db: AsyncSession, schedule: SourceSchedule) -> None:
    await db.delete(schedule)
    await db.commit()
