"""
TelegramTarget — подключённый Telegram-канал для АВТОПОСТИНГА (метод: Bot API).

Одна запись = один канал воркспейса, куда постим через бота клиента.
Токен бота хранится ЗАШИФРОВАННЫМ (token_crypto / Fernet).

Отдельно от Source: Source = ЧТЕНИЕ трендов, TelegramTarget = ЗАПИСЬ (постинг).
"""
from __future__ import annotations

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    func,
)
from app.db.database import Base


class TelegramTarget(Base):
    __tablename__ = "telegram_targets"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Человекочитаемое имя ("Мой новостной канал")
    title = Column(String(255), nullable=False)

    # Токен бота @BotFather — ХРАНИТСЯ ЗАШИФРОВАННЫМ (Fernet)
    bot_token_encrypted = Column(String(1024), nullable=False)

    # Канал: @username ИЛИ -100xxxxxxxxxx
    channel_ref = Column(String(255), nullable=False)

    # Кэш от getMe при подключении (для UI: "@my_bot")
    bot_username = Column(String(255), nullable=True)
    # Кэш от getChat (title канала для UI)
    channel_title = Column(String(255), nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )
