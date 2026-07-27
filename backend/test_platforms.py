import asyncio
from app.db.database import async_session_maker
from app.models.trend_item import TrendItem
from app.core.worker import broker, download_trend_video_task

TEST_LINKS = [
    {"platform": "tiktok", "url": "https://www.tiktok.com/@kseauty/video/7660238094901267730?is_from_webapp=1&sender_device=pc&web_id=7665004626073617953"},
    {"platform": "youtube", "url": "https://youtube.com/shorts/ylXnD-E9vA0?si=1saWJ-se-ZusQnI8"}
]

async def main():
    print("Подключаемся к Taskiq...")
    await broker.startup()

    async with async_session_maker() as db:
        for item in TEST_LINKS:
            print(f"Создаем запись для {item['platform']}...")
            
            new_trend = TrendItem(
                workspace_id=1, 
                platform=item["platform"],
                source_type="manual", # <-- Вот тот самый фикс!
                url=item["url"],
                status="new"
            )
            db.add(new_trend)
            await db.commit()
            await db.refresh(new_trend)
            
            print(f"✅ Тренд ID {new_trend.id} создан в БД. Отправляем задачу воркеру...")
            await download_trend_video_task.kiq(new_trend.id)

    print("Задачи успешно отправлены! Закрываем соединение.")
    await broker.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
