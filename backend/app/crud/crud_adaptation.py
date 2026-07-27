from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.adaptation import AdaptationIdea
from app.schemas.adaptation import AdaptationIdeaCreate

async def create_adaptation(db: AsyncSession, obj_in: AdaptationIdeaCreate) -> AdaptationIdea:
    db_obj = AdaptationIdea(**obj_in.model_dump())
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_adaptations_by_trend(db: AsyncSession, trend_id: int) -> list[AdaptationIdea]:
    result = await db.execute(
        select(AdaptationIdea)
        .where(AdaptationIdea.trend_item_id == trend_id)
        .order_by(AdaptationIdea.created_at.desc())
    )
    return list(result.scalars().all())

async def get_adaptation_by_id(db: AsyncSession, idea_id: int) -> AdaptationIdea | None:
    result = await db.execute(select(AdaptationIdea).where(AdaptationIdea.id == idea_id))
    return result.scalar_one_or_none()
    
async def delete_adaptation(db: AsyncSession, idea: AdaptationIdea):
    await db.delete(idea)
    await db.commit()