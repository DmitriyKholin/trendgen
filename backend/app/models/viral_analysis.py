from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, JSON, func
from sqlalchemy.orm import relationship

from app.db.database import Base


class ViralAnalysis(Base):
    __tablename__ = "viral_analyses"

    id = Column(Integer, primary_key=True, index=True)
    trend_item_id = Column(
        Integer,
        ForeignKey("trend_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # structured fields (из LLM JSON)
    hook = Column(Text, nullable=True)
    topic = Column(String(500), nullable=True)
    format_type = Column(String(100), nullable=True)

    # JSON-блоки
    structure = Column(JSON, nullable=True)
    emotional_triggers = Column(JSON, nullable=True)
    retention_mechanics = Column(JSON, nullable=True)
    viral_mechanism = Column(JSON, nullable=True)       # why it works
    adaptation_potential = Column(JSON, nullable=True)  # how to adapt
    risks = Column(JSON, nullable=True)

    summary = Column(Text, nullable=True)
    raw_response = Column(JSON, nullable=True)

    # async lifecycle
    status = Column(String(50), default="pending", nullable=False, index=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    trend_item = relationship("TrendItem", back_populates="viral_analyses")
    generated_scripts = relationship(
        "GeneratedScript",
        back_populates="viral_analysis",
    )
