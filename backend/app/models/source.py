from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    Text,
    DateTime,
    ForeignKey,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.database import Base


# ---------------------------------------------------------------------------
# Допустимые типы источников (храним как строку, валидируем на уровне схем).
# instagram_profile / instagram_hashtag / youtube_channel / youtube_search /
# telegram_channel / tiktok_profile / manual_collection
# ---------------------------------------------------------------------------


class Source(Base):
    """Источник трендов: откуда система ищет ролики."""

    __tablename__ = "sources"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    # Тип источника: instagram_profile, youtube_channel, telegram_channel и т.д.
    source_type = Column(String(50), index=True, nullable=False)

    # Человекочитаемое название источника
    title = Column(String(255), nullable=False)

    # Что именно ищем: username / #hashtag / channel_id / поисковый запрос
    query = Column(String(512), nullable=True)

    # Прямая ссылка на источник (если применимо)
    url = Column(String(2048), nullable=True)

    # Гибкие настройки под конкретный тип источника
    config = Column(JSONB, nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)

    # active / paused / error
    status = Column(String(50), default="active", index=True, nullable=False)

    last_error = Column(Text, nullable=True)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    workspace = relationship("Workspace")

    accounts = relationship(
        "SourceAccount",
        back_populates="source",
        cascade="all, delete-orphan",
    )
    schedules = relationship(
        "SourceSchedule",
        back_populates="source",
        cascade="all, delete-orphan",
    )

    # Ролики, подтянутые из этого источника.
    # passive_deletes=True — фактический SET NULL делает БД (ondelete="SET NULL" в FK).
    trend_items = relationship(
        "TrendItem",
        back_populates="source",
        passive_deletes=True,
    )


class SourceAccount(Base):
    """Привязка источника к конкретному аккаунту/учётке платформы.

    Пригодится, когда парсинг/аналитика пойдёт через официальные API
    (например Meta API для Instagram) под конкретным подключённым аккаунтом.
    """

    __tablename__ = "source_accounts"

    id = Column(Integer, primary_key=True, index=True)

    source_id = Column(
        Integer,
        ForeignKey("sources.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    platform = Column(String(50), nullable=False)

    # Внешний ID аккаунта на платформе
    external_id = Column(String(255), index=True, nullable=True)
    username = Column(String(255), index=True, nullable=True)

    # Служебные данные / токены-ссылки / meta (без секретов в открытом виде)
    meta = Column(JSONB, nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    source = relationship("Source", back_populates="accounts")


class SourceSchedule(Base):
    """Расписание опроса источника."""

    __tablename__ = "source_schedules"

    id = Column(Integer, primary_key=True, index=True)

    source_id = Column(
        Integer,
        ForeignKey("sources.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    # Периодичность в минутах (простой вариант)
    interval_minutes = Column(Integer, default=1440, nullable=False)

    # Опциональное cron-выражение (на будущее, если нужно точное расписание)
    cron = Column(String(120), nullable=True)

    is_enabled = Column(Boolean, default=True, nullable=False)

    # Приоритет постановки в очередь (меньше = раньше)
    priority = Column(Integer, default=100, server_default="100", nullable=False)

    # Счётчик подряд идущих ошибок и лимит до авто-паузы
    error_count = Column(Integer, default=0, server_default="0", nullable=False)
    max_errors = Column(Integer, default=5, server_default="5", nullable=False)

    # Максимальная случайная задержка (сек) при постановке задачи в очередь
    jitter_seconds = Column(Integer, default=60, server_default="60", nullable=False)

    next_run_at = Column(DateTime(timezone=True), nullable=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    source = relationship("Source", back_populates="schedules")
