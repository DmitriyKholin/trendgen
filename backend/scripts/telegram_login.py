"""
Разовый CLI для логина Telegram тех-аккаунта (Telethon).

Что делает:
  1. Спрашивает номер телефона тех-аккаунта.
  2. Присылает код в Telegram, ты его вводишь.
  3. Если включена 2FA — спросит пароль.
  4. Генерирует session string, СРАЗУ шифрует его через token_crypto (Fernet)
     и печатает зашифрованную строку в консоль.

Файл сессии на диск НЕ пишется. Печатается только зашифрованная строка,
которую потом положим в БД (SourceAccount.meta.session_encrypted) через API.

Запуск (из /opt/trendgen/backend, с активным venv):
    python -m scripts.telegram_login

ВАЖНО: используй ОТДЕЛЬНЫЙ тех-аккаунт под сервис, не личный.
"""

from __future__ import annotations

import asyncio
import os
import sys

# --- Настройка путей и .env ---------------------------------------------------
# Скрипт лежит в backend/scripts/, а модули приложения — в backend/app/.
# Добавляем корень backend в sys.path, чтобы работал импорт app.*
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from telethon import TelegramClient  # noqa: E402
from telethon.sessions import StringSession  # noqa: E402

from app.core.token_crypto import encrypt_token  # noqa: E402


API_ID_RAW = os.getenv("TELEGRAM_API_ID", "").strip()
API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()


async def main() -> None:
    if not API_ID_RAW or not API_HASH:
        print("❌ TELEGRAM_API_ID / TELEGRAM_API_HASH не заданы в .env")
        sys.exit(1)

    try:
        api_id = int(API_ID_RAW)
    except ValueError:
        print(f"❌ TELEGRAM_API_ID должен быть числом, получено: {API_ID_RAW!r}")
        sys.exit(1)

    print("=" * 60)
    print(" TrendGen — логин Telegram тех-аккаунта (Telethon)")
    print("=" * 60)
    print(" Используй ОТДЕЛЬНЫЙ аккаунт под сервис, не личный.")
    print(" Телефон в формате: +79991234567")
    print("-" * 60)

    # StringSession() пустой => Telethon проведёт интерактивный логин
    client = TelegramClient(StringSession(), api_id, API_HASH)

    # client.start() сам спросит телефон, код и (если надо) 2FA-пароль
    await client.start()

    me = await client.get_me()
    session_string = client.session.save()

    await client.disconnect()

    encrypted = encrypt_token(session_string)

    print()
    print("=" * 60)
    print("✅ УСПЕШНО. Аккаунт авторизован:")
    print(f"   ID:        {me.id}")
    print(f"   Username:  @{me.username}" if me.username else "   Username:  (нет)")
    print(f"   Имя:       {me.first_name or ''} {me.last_name or ''}".rstrip())
    print("=" * 60)
    print()
    print("🔐 ЗАШИФРОВАННАЯ session string (скопируй ЦЕЛИКОМ):")
    print()
    print(encrypted)
    print()
    print("=" * 60)
    print("Дальше: эту строку мы положим в БД через API (следующий шаг).")
    print("НЕ публикуй её и не коммить в git.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
