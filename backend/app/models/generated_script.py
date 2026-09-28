from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Text,
    Float,
    JSON,
    func,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class GeneratedScript(Base):
    __tablename__ = "generated_scripts"

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # NULLABLE: faceless-скрипты (Ветка 2, Режим A) не привязаны к тренду.
    # Ветка 1 всегда передаёт trend_item_id — её поведение не меняется.
    trend_item_id = Column(
        Integer,
        ForeignKey("trend_items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    viral_analysis_id = Column(
        Integer,
        ForeignKey("viral_analyses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Связь с идеей адаптации
    adaptation_idea_id = Column(
        Integer,
        ForeignKey("adaptation_ideas.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title = Column(String(500), nullable=False)
    hook = Column(Text, nullable=True)
    script_text = Column(Text, nullable=False)
    cta = Column(Text, nullable=True)
    caption = Column(Text, nullable=True)

    hashtags = Column(JSON, nullable=True)
    shot_list = Column(JSON, nullable=True)

    estimated_duration = Column(Float, nullable=True)

    status = Column(String(50), default="draft", nullable=False, index=True)

    # Варианты: live | ai | cartoon | faceless (Ветка 2)
    script_type = Column(String(20), default="live", nullable=False, index=True)

    # Папка: live_video, ai_video, cartoon, faceless
    folder = Column(String(50), default="live_video", nullable=False, index=True)

    instagram_media_id = Column(
        Integer,
        ForeignKey("instagram_media.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)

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
    workspace = relationship("Workspace", back_populates="generated_scripts")
    trend_item = relationship("TrendItem", back_populates="generated_scripts")
    viral_analysis = relationship(
        "ViralAnalysis",
        back_populates="generated_scripts",
    )

    adaptation_idea = relationship(
        "AdaptationIdea",
        back_populates="generated_scripts",
    )

    instagram_media = relationship(
        "InstagramMedia",
        back_populates="generated_scripts",
        foreign_keys=[instagram_media_id],
    )
    content_plan_items = relationship(
        "ContentPlanItem",
        back_populates="generated_script",
        foreign_keys="ContentPlanItem.generated_script_id",
    )
