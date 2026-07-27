from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, JSON, func
from sqlalchemy.orm import relationship

from app.db.database import Base


class BrandProfile(Base):
    """
    Профиль бренда воркспейса.
    Нужен, чтобы сценарии и адаптации были не абстрактными, а под конкретный бренд.
    """

    __tablename__ = "brand_profiles"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # brand_name в ToDo = name (уже использовался в viral analysis)
    name = Column(String(255), nullable=False)

    niche = Column(Text, nullable=True)
    target_audience = Column(Text, nullable=True)
    tone_of_voice = Column(Text, nullable=True)

    # продукты/услуги: ["SaaS", "консалтинг"] или текст
    products = Column(JSON, nullable=True)
    # цели контента: ["лиды", "узнаваемость"]
    content_goals = Column(JSON, nullable=True)
    # запрещённые темы: ["политика", "конкуренты"]
    forbidden_topics = Column(JSON, nullable=True)
    # preferred formats: ["talking_head", "listicle", "storytime"]
    preferred_formats = Column(JSON, nullable=True)

    # ru / en / ...
    language = Column(String(20), nullable=True, default="ru")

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

    workspace = relationship("Workspace", back_populates="brand_profiles")