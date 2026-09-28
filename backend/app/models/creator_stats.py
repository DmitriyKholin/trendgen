from sqlalchemy import (
    Column,
    Integer,
    String,
    BigInteger,
    Float,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class CreatorStats(Base):
    """Базовая линия автора (creator baseline).

    Агрегированная статистика по всем роликам одного автора в рамках
    workspace + platform. Нужна, чтобы оценивать аномальность конкретного
    ролика ОТНОСИТЕЛЬНО автора (viral multiplier), а не в абсолютных числах.

    Уникальность: (workspace_id, platform, author_username).
    Пересчитывается при синке источника.
    """

    __tablename__ = "creator_stats"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "platform",
            "author_username",
            name="uq_creator_stats_ws_platform_author",
        ),
        Index(
            "ix_creator_stats_ws_platform_author",
            "workspace_id",
            "platform",
            "author_username",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    platform = Column(String(50), index=True, nullable=False)
    author_username = Column(String(255), index=True, nullable=False)

    # Сколько роликов автора учтено в расчёте
    videos_count = Column(Integer, default=0, server_default="0", nullable=False)

    # Базовая линия по просмотрам
    avg_views = Column(Float, default=0.0, server_default="0", nullable=False)
    median_views = Column(Float, default=0.0, server_default="0", nullable=False)

    # Базовая линия по вовлечённости
    avg_likes = Column(Float, default=0.0, server_default="0", nullable=False)
    avg_comments = Column(Float, default=0.0, server_default="0", nullable=False)
    # Средний ER = (likes+comments+shares+saves)/views
    avg_engagement_rate = Column(Float, default=0.0, server_default="0", nullable=False)

    # Темп роста: (свежая половина vs старая половина) по средним просмотрам.
    # > 0 — автор растёт, < 0 — падает. Может быть NULL, если мало данных.
    growth_rate = Column(Float, nullable=True)

    # Кол-во подписчиков автора (если известно) — берём максимум из роликов
    followers_count = Column(BigInteger, nullable=True)

    last_recalculated_at = Column(DateTime(timezone=True), nullable=True)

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
