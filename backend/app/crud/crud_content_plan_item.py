from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content_plan_item import ContentPlanItem, ContentPlanStatus
from app.models.generated_script import GeneratedScript
from app.schemas.content_plan_item import (
    ContentPlanItemCreate,
    ContentPlanItemUpdate,
)


async def create_content_plan_item(
    db: AsyncSession,
    obj_in: ContentPlanItemCreate,
) -> ContentPlanItem:
    db_obj = ContentPlanItem(
        workspace_id=obj_in.workspace_id,
        generated_script_id=obj_in.generated_script_id,
        title=obj_in.title,
        platform=obj_in.platform or "instagram",
        planned_date=obj_in.planned_date,
        status=obj_in.status or ContentPlanStatus.idea,
        responsible_user_id=obj_in.responsible_user_id,
        notes=obj_in.notes,
        published_url=obj_in.published_url,
        published_at=obj_in.published_at,
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def get_content_plan_item(
    db: AsyncSession,
    item_id: int,
) -> Optional[ContentPlanItem]:
    result = await db.execute(
        select(ContentPlanItem).where(ContentPlanItem.id == item_id)
    )
    return result.scalar_one_or_none()


async def list_content_plan_items(
    db: AsyncSession,
    workspace_id: int,
    *,
    status: Optional[ContentPlanStatus] = None,
    platform: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    responsible_user_id: Optional[int] = None,
    generated_script_id: Optional[int] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[ContentPlanItem]:
    conditions = [ContentPlanItem.workspace_id == workspace_id]

    if status is not None:
        conditions.append(ContentPlanItem.status == status)
    if platform:
        conditions.append(ContentPlanItem.platform == platform)
    if date_from is not None:
        conditions.append(ContentPlanItem.planned_date >= date_from)
    if date_to is not None:
        conditions.append(ContentPlanItem.planned_date <= date_to)
    if responsible_user_id is not None:
        conditions.append(
            ContentPlanItem.responsible_user_id == responsible_user_id
        )
    if generated_script_id is not None:
        conditions.append(
            ContentPlanItem.generated_script_id == generated_script_id
        )

    result = await db.execute(
        select(ContentPlanItem)
        .where(and_(*conditions))
        .order_by(
            ContentPlanItem.planned_date.asc().nulls_last(),
            ContentPlanItem.created_at.desc(),
        )
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


async def update_content_plan_item(
    db: AsyncSession,
    db_obj: ContentPlanItem,
    obj_in: ContentPlanItemUpdate,
) -> ContentPlanItem:
    data = obj_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(db_obj, field, value)
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def set_content_plan_status(
    db: AsyncSession,
    db_obj: ContentPlanItem,
    status: ContentPlanStatus,
) -> ContentPlanItem:
    db_obj.status = status
    if status == ContentPlanStatus.published and db_obj.published_at is None:
        db_obj.published_at = datetime.now(timezone.utc)
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def create_from_script(
    db: AsyncSession,
    script: GeneratedScript,
    *,
    planned_date: Optional[date] = None,
    platform: Optional[str] = None,
    responsible_user_id: Optional[int] = None,
    notes: Optional[str] = None,
    status: ContentPlanStatus = ContentPlanStatus.selected,
) -> ContentPlanItem:
    """
    Пункт контент-плана из GeneratedScript (ToDo 13).
    """
    db_obj = ContentPlanItem(
        workspace_id=script.workspace_id,
        generated_script_id=script.id,
        title=script.title,
        platform=platform or "instagram",
        planned_date=planned_date,
        status=status,
        responsible_user_id=responsible_user_id,
        notes=notes,
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def delete_content_plan_item(
    db: AsyncSession,
    db_obj: ContentPlanItem,
) -> None:
    await db.delete(db_obj)
    await db.commit()
