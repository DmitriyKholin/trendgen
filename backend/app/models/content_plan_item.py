import enum
from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Text,
    Date,
    Enum,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.database import Base


class ContentPlanStatus(str, enum.Enum):
    """
    Production pipeline статусы (ToDo 13.2).
    Контент — это процесс, а не просто генерация текста.
    """

    idea = "idea"
    selected = "selected"
    script_ready = "script_ready"
    recording = "recording"
    editing = "editing"
    ready_to_publish = "ready_to_publish"
    published = "published"
    analyzed = "analyzed"
    # --- автопостинг (Ф10.1-b): новые значения ТОЛЬКО в конец ---
    scheduled = "scheduled"
    publishing = "publishing"
    publish_failed = "publish_failed"


class ContentPlanItem(Base):
    """
    Элемент контент-плана / production pipeline.
    Превращает сценарии в задачи с датой, статусом и ответственным.
    ToDo 13.1
    """

    __tablename__ = "content_plan_items"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    generated_script_id = Column(
        Integer,
        ForeignKey("generated_scripts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title = Column(String(500), nullable=False)
    # instagram | youtube | telegram | tiktok | other
    platform = Column(String(50), nullable=False, default="instagram", index=True)

    planned_date = Column(Date, nullable=True, index=True)

    status = Column(
        Enum(ContentPlanStatus, name="content_plan_status", native_enum=False),
        default=ContentPlanStatus.idea,
        nullable=False,
        index=True,
    )

    responsible_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    notes = Column(Text, nullable=True)
    published_url = Column(String(2048), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)

    # --- автопостинг (Ф10.1-b): все поля nullable — старые записи не ломаются ---
    media_asset_id = Column(
        Integer,
        ForeignKey("media_assets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    scheduled_at = Column(DateTime(timezone=True), nullable=True, index=True)
    # полиморфная ссылка на аккаунт/канал (id из telegram_targets / youtube_accounts / instagram_accounts).
    # без FK — таблицы аккаунтов разные для платформ; валидация в CRUD/endpoint по platform.
    publish_target_id = Column(Integer, nullable=True)
    publish_error = Column(Text, nullable=True)
    publish_job_id = Column(
        Integer,
        ForeignKey("publish_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    # --- Фаза 4 (диспетчер мультиплатформа): доп. настройки постинга ---
    # privacy_status / tags / hashtags / share_to_feed / is_short и т.п.
    # Пробрасывается в PublishJob.extra диспетчером как есть.
    publish_extra = Column(JSONB, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Связи
    workspace = relationship("Workspace", back_populates="content_plan_items")
    generated_script = relationship(
        "GeneratedScript",
        back_populates="content_plan_items",
        foreign_keys=[generated_script_id],
    )
    responsible_user = relationship(
        "User",
        foreign_keys=[responsible_user_id],
    )
    # --- автопостинг (Ф10.1-b) ---
    media_asset = relationship("MediaAsset", foreign_keys=[media_asset_id])
