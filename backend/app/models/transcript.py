from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, Float, JSON, func
from sqlalchemy.orm import relationship

from app.db.database import Base

class Transcript(Base):
    __tablename__ = "transcripts"

    id = Column(Integer, primary_key=True, index=True)
    trend_item_id = Column(Integer, ForeignKey("trend_items.id", ondelete="CASCADE"), nullable=False, index=True)
    media_asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    
    language = Column(String(50), nullable=True)
    text = Column(Text, nullable=False)
    segments = Column(JSON, nullable=True)  # Храним таймкоды: [{"start": 0, "end": 2.5, "text": "Привет"}]
    duration_seconds = Column(Float, nullable=True)
    
    status = Column(String(50), default="completed", nullable=False)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Связи
    trend_item = relationship("TrendItem", back_populates="transcripts")
    media_asset = relationship("MediaAsset", back_populates="transcript")
