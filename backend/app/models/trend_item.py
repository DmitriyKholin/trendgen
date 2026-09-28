from sqlalchemy import Column, Integer, String, ForeignKey, Text, BigInteger, Float, DateTime, JSON, Boolean, func
from sqlalchemy.orm import relationship

from app.db.database import Base

class TrendItem(Base):
    __tablename__ = "trend_items"

    id = Column(Integer, primary_key=True, index=True)
    
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False)
    
    platform = Column(String(50), index=True, nullable=False)
    source_type = Column(String(50), nullable=False)
    
    url = Column(String(2048), unique=True, index=True, nullable=False)
    author_username = Column(String(255), index=True)
    caption = Column(Text)
    
    # НОВОЕ ПОЛЕ ДЛЯ ВИЗУАЛА
    visual_description = Column(Text, nullable=True)
    # Превью ролика (для карточек источника и Тренд-радара)
    thumbnail_url = Column(String(2048), nullable=True)

    # Связь с источником, из которого подтянут ролик (SET NULL — тренды не теряются при удалении источника)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="SET NULL"), index=True, nullable=True)
    
    published_at = Column(DateTime(timezone=True))
    
    views = Column(BigInteger, default=0)
    likes = Column(BigInteger, default=0)
    comments = Column(BigInteger, default=0)
    shares = Column(BigInteger, default=0)
    saves = Column(BigInteger, default=0)
    author_followers_count = Column(BigInteger, default=0)
    
    trend_score = Column(Float, default=0.0, index=True)
    score_breakdown = Column(JSON, nullable=True)  # разбивка скора по компонентам (шаг 3.3)
    status = Column(String(50), default="new", index=True, nullable=False)

    # --- Авто-pipeline (Шаг 3.4) ---
    # AI сам выбрал этот ролик (score > threshold) и прогнал через pipeline.
    auto_selected = Column(Boolean, default=False, server_default="false", index=True, nullable=False)
    # Прогресс авто-обработки: NULL / queued / processing / done /
    #   skipped_no_video / skipped_limit / failed
    auto_pipeline_status = Column(String(50), nullable=True, index=True)
    
    created_at = Column(DateTime(timezone=True), default=func.now(), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), server_default=func.now(), onupdate=func.now(), nullable=False)

    workspace = relationship("Workspace", back_populates="trend_items")
    source = relationship("Source", back_populates="trend_items")
    media_assets = relationship("MediaAsset", back_populates="trend_item", cascade="all, delete-orphan")
    transcripts = relationship("Transcript", back_populates="trend_item", cascade="all, delete-orphan")
    viral_analyses = relationship("ViralAnalysis", back_populates="trend_item", cascade="all, delete-orphan") 
    generated_scripts = relationship(
        "GeneratedScript",
        back_populates="trend_item",
        cascade="all, delete-orphan",
    )
