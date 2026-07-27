from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.brand import BrandProfile
from app.schemas.brand_profile import BrandProfileCreate, BrandProfileUpdate


async def create_brand_profile(
    db: AsyncSession,
    obj_in: BrandProfileCreate,
) -> BrandProfile:
    db_obj = BrandProfile(
        workspace_id=obj_in.workspace_id,
        name=obj_in.name,
        tone_of_voice=obj_in.tone_of_voice,
        target_audience=obj_in.target_audience,
        niche=obj_in.niche,
        products=obj_in.products,
        content_goals=obj_in.content_goals,
        forbidden_topics=obj_in.forbidden_topics,
        preferred_formats=obj_in.preferred_formats,
        language=obj_in.language,
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def get_brand_profile(
    db: AsyncSession,
    brand_id: int,
) -> Optional[BrandProfile]:
    result = await db.execute(
        select(BrandProfile).where(BrandProfile.id == brand_id)
    )
    return result.scalar_one_or_none()


async def list_brand_profiles_by_workspace(
    db: AsyncSession,
    workspace_id: int,
) -> List[BrandProfile]:
    result = await db.execute(
        select(BrandProfile)
        .where(BrandProfile.workspace_id == workspace_id)
        .order_by(BrandProfile.id.asc())
    )
    return list(result.scalars().all())


async def update_brand_profile(
    db: AsyncSession,
    db_obj: BrandProfile,
    obj_in: BrandProfileUpdate,
) -> BrandProfile:
    data = obj_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(db_obj, field, value)
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def delete_brand_profile(
    db: AsyncSession,
    db_obj: BrandProfile,
) -> None:
    await db.delete(db_obj)
    await db.commit()
