import sys
import asyncio
sys.path.append('/opt/trendgen/backend')
from app.db.database import async_session_maker
from app.models.trend_item import TrendItem
from sqlalchemy.future import select

async def main():
    async with async_session_maker() as db:
        result = await db.execute(select(TrendItem).where(TrendItem.id == 13))
        trend = result.scalar_one_or_none()
        if trend:
            print("="*40)
            print(f"Данные из Базы Данных для тренда #13:")
            print(f"URL: {trend.url}")
            print(f"Просмотры (views): {trend.views}")
            print(f"Лайки (likes): {trend.likes}")
            print(f"Комменты (comments): {trend.comments}")
            print("="*40)
        else:
            print("Тренд не найден в БД")

asyncio.run(main())
