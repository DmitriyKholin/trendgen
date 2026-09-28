from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, BigInteger, Float, func
from sqlalchemy.orm import relationship
from app.db.database import Base

class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False)
    trend_item_id = Column(Integer, ForeignKey("trend_items.id", ondelete="CASCADE"), index=True, nullable=True)
    
    file_type = Column(String(50), nullable=False) # например: 'video', 'audio', 'thumbnail'
    mime_type = Column(String(100), nullable=False) # например: 'video/mp4'
    file_name = Column(String(255), nullable=False)
    storage_path = Column(String(1024), nullable=False) # путь к файлу локально или ключ в S3
    
    duration_seconds = Column(Float, nullable=True) # Длительность ролика
    size_bytes = Column(BigInteger, nullable=False) # BigInteger, так как видео весят много
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    file_deleted_at = Column(DateTime(timezone=True), nullable=True)

    # Связи
    workspace = relationship("Workspace", back_populates="media_assets")
    trend_item = relationship("TrendItem", back_populates="media_assets")
    transcript = relationship("Transcript", back_populates="media_asset", uselist=False, cascade="all, delete-orphan")
