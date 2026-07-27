from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, JSON, func
from sqlalchemy.orm import relationship

from app.db.database import Base


class AdaptationIdea(Base):
    __tablename__ = "adaptation_ideas"

    id = Column(Integer, primary_key=True, index=True)
    
    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trend_item_id = Column(
        Integer,
        ForeignKey("trend_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    viral_analysis_id = Column(
        Integer,
        ForeignKey("viral_analyses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Сохраненные фильтры на момент генерации (чтобы помнить, по каким ЦА мы это создали)
    niche = Column(String(255), nullable=True)
    target_audiences = Column(JSON, nullable=True) # Массив выбранных ЦА
    tone_of_voice = Column(String(255), nullable=True)
    video_type = Column(String(255), nullable=True) # реклама, обучалка, развлекалка
    geo = Column(String(100), nullable=True)

    # Сама идея
    folder = Column(String(50), nullable=False, index=True) # 'ai_video', 'cartoon', 'live_video'
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=False)
    risks = Column(Text, nullable=True) # Подсветим риски на фронте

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

    # Связь со сценариями (из одной идеи может родиться несколько сценариев)
    generated_scripts = relationship(
        "GeneratedScript",
        back_populates="adaptation_idea",
        cascade="all, delete-orphan"
    )