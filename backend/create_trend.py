import asyncio
from datetime import datetime, timezone
from app.db.database import async_session_maker
from app.models.trend_item import TrendItem

async def create_test_trend():
    async with async_session_maker() as db:
        now = datetime.now(timezone.utc)
        trend = TrendItem(
            workspace_id=1,
            platform="tiktok",
            source_type="video",
            url="https://tiktok.com/@test/video/1234567890",
            caption="Тестовый тренд для проверки медиа",
            created_at=now,
            updated_at=now
        )
        db.add(trend)
        await db.commit()
        await db.refresh(trend)
        print(f"Успех! Тренд создан. Используй trend_id = {trend.id} в Swagger.")

if __name__ == "__main__":
    asyncio.run(create_test_trend())
