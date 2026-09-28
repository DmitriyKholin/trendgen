from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Boolean
from sqlalchemy.orm import relationship
from app.db.database import Base


class YouTubeAccount(Base):
    __tablename__ = "youtube_accounts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Ф0.1: привязка к воркспейсу (nullable сначала — для совместимости
    # с существующей записью; заполним/сделаем NOT NULL в Фазе 2.4).
    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    channel_id = Column(String, unique=True, index=True, nullable=True)  # ID канала получим позже
    channel_name = Column(String, nullable=True)
    access_token = Column(String, nullable=False)
    refresh_token = Column(String, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)

    # Ф0.1: единый вид с IG/Telegram (мягкое отключение таргета).
    is_active = Column(Boolean, nullable=False, default=True)

    # Связь с пользователем (как было)
    user = relationship("User", backref="youtube_accounts")
    # Связь с воркспейсом (без back_populates — чтобы не трогать workspace.py)
    workspace = relationship("Workspace")
