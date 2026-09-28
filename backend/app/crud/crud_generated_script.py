from datetime import datetime, timezone
from typing import List, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.generated_script import GeneratedScript
from app.models.instagram_media import InstagramMedia
from app.schemas.generated_script import GeneratedScriptCreate, GeneratedScriptUpdate


async def create_generated_script(
    db: AsyncSession,
    obj_in: GeneratedScriptCreate,
) -> GeneratedScript:
    db_obj = GeneratedScript(
        workspace_id=obj_in.workspace_id,
        trend_item_id=obj_in.trend_item_id,
        viral_analysis_id=obj_in.viral_analysis_id,
        title=obj_in.title,
        script_type=obj_in.script_type, # <-- ТЕПЕРЬ СОХРАНЯЕМ ТИП!
        hook=obj_in.hook,
        script_text=obj_in.script_text,
        cta=obj_in.cta,
        caption=obj_in.caption,
        hashtags=obj_in.hashtags,
        shot_list=obj_in.shot_list,
        estimated_duration=obj_in.estimated_duration,
        status=obj_in.status or "draft",
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def create_generated_scripts_bulk(
    db: AsyncSession,
    items: Sequence[GeneratedScriptCreate],
) -> List[GeneratedScript]:
    db_objs: List[GeneratedScript] = []
    for obj_in in items:
        db_obj = GeneratedScript(
            workspace_id=obj_in.workspace_id,
            trend_item_id=obj_in.trend_item_id,
            viral_analysis_id=obj_in.viral_analysis_id,
            title=obj_in.title,
            script_type=obj_in.script_type, # <-- ТЕПЕРЬ СОХРАНЯЕМ ТИП!
            hook=obj_in.hook,
            script_text=obj_in.script_text,
            cta=obj_in.cta,
            caption=obj_in.caption,
            hashtags=obj_in.hashtags,
            shot_list=obj_in.shot_list,
            estimated_duration=obj_in.estimated_duration,
            status=obj_in.status or "draft",
        )
        db.add(db_obj)
        db_objs.append(db_obj)

    await db.commit()
    for obj in db_objs:
        await db.refresh(obj)
    return db_objs


async def get_generated_script(
    db: AsyncSession,
    script_id: int,
) -> Optional[GeneratedScript]:
    result = await db.execute(
        select(GeneratedScript).where(GeneratedScript.id == script_id)
    )
    return result.scalar_one_or_none()


async def get_generated_script_with_media(
    db: AsyncSession,
    script_id: int,
) -> Optional[GeneratedScript]:
    result = await db.execute(
        select(GeneratedScript)
        .options(selectinload(GeneratedScript.instagram_media))
        .where(GeneratedScript.id == script_id)
    )
    return result.scalar_one_or_none()


async def list_generated_scripts_by_trend(
    db: AsyncSession,
    trend_item_id: int,
) -> List[GeneratedScript]:
    result = await db.execute(
        select(GeneratedScript)
        .where(GeneratedScript.trend_item_id == trend_item_id)
        .order_by(GeneratedScript.created_at.desc())
    )
    return list(result.scalars().all())


async def list_generated_scripts_by_workspace(
    db: AsyncSession,
    workspace_id: int,
    limit: int = 50,
) -> List[GeneratedScript]:
    result = await db.execute(
        select(GeneratedScript)
        .where(GeneratedScript.workspace_id == workspace_id)
        .order_by(GeneratedScript.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def update_generated_script(
    db: AsyncSession,
    db_obj: GeneratedScript,
    obj_in: GeneratedScriptUpdate,
) -> GeneratedScript:
    data = obj_in.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(db_obj, field, value)
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def set_script_status(
    db: AsyncSession,
    db_obj: GeneratedScript,
    status: str,
) -> GeneratedScript:
    db_obj.status = status
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def link_script_to_media(
    db: AsyncSession,
    db_obj: GeneratedScript,
    media: InstagramMedia,
    *,
    status: str = "published",
) -> GeneratedScript:
    db_obj.instagram_media_id = media.id
    db_obj.status = status
    db_obj.published_at = media.published_at or datetime.now(timezone.utc)
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def unlink_script_from_media(
    db: AsyncSession,
    db_obj: GeneratedScript,
    *,
    new_status: str = "ready",
) -> GeneratedScript:
    db_obj.instagram_media_id = None
    db_obj.published_at = None
    db_obj.status = new_status
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


async def delete_generated_script(
    db: AsyncSession,
    db_obj: GeneratedScript,
) -> None:
    await db.delete(db_obj)
    await db.commit()

async def create_faceless_script(
    db: AsyncSession,
    *,
    workspace_id: int,
    title: str,
    script_text: str,
    hook: Optional[str] = None,
    cta: Optional[str] = None,
    caption: Optional[str] = None,
    hashtags: Optional[List[str]] = None,
    shot_list: Optional[List[dict]] = None,
    estimated_duration: Optional[float] = None,
    status: str = "draft",
) -> GeneratedScript:
    """
    Создать faceless-скрипт (Ветка 2, AI-Фабрика).

    Отличия от Ветки 1:
      - trend_item_id = NULL (тема не из тренда, а из ручного ввода / RSS);
      - script_type = 'faceless', folder = 'faceless';
      - НЕ добавляется в trend.generated_scripts, поэтому cascade
        delete-orphan на TrendItem его не затрагивает.

    shot_list здесь используем как список СЦЕН faceless-раскадровки
    (text + background_query), совместимо с JSON-колонкой shot_list.
    """
    db_obj = GeneratedScript(
        workspace_id=workspace_id,
        trend_item_id=None,
        viral_analysis_id=None,
        adaptation_idea_id=None,
        title=title[:500],
        script_type="faceless",
        folder="faceless",
        hook=hook,
        script_text=script_text,
        cta=cta,
        caption=caption,
        hashtags=hashtags,
        shot_list=shot_list,
        estimated_duration=estimated_duration,
        status=status,
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj
