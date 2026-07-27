import asyncio
from app.core.worker import broker, transcribe_media_task

async def main():
    print("Подключаемся к брокеру...")
    await broker.startup()
    print("Отправляем тестовую задачу в Taskiq...")
    # Отправляем фейковый ID медиа
    await transcribe_media_task.kiq(999999) 
    print("Задача успешно улетела!")
    await broker.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
