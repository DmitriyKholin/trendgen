from sqlalchemy.ext.asyncio import AsyncSession
from app.models.media_asset import MediaAsset

async def create_media_asset(
    db: AsyncSession,
    workspace_id: int,
    trend_item_id: int,
    file_type: str,
    mime_type: str,
    file_name: str,
    storage_path: str,
    size_bytes: int
) -> MediaAsset:
    
    db_obj = MediaAsset(
        workspace_id=workspace_id,
        trend_item_id=trend_item_id,
        file_type=file_type,
        mime_type=mime_type,
        file_name=file_name,
        storage_path=storage_path,
        size_bytes=size_bytes
    )
    
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    
    return db_obj