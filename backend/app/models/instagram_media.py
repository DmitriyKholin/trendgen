from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Text,
    BigInteger,
    Float,
    JSON,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class InstagramMedia(Base):
    """
    Собственные Reels/посты подключённого Instagram-аккаунта.
    ToDo 11.4: media id, permalink, caption, timestamp, type, thumbnail, metrics, insights.
    ToDo 12.2/12.3: benchmarks + link from generated scripts.
    """

    __tablename__ = "instagram_media"
    __table_args__ = (
        UniqueConstraint(
            "instagram_account_id",
            "ig_media_id",
            name="uq_instagram_media_account_ig_media",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    instagram_account_id = Column(
        Integer,
        ForeignKey("instagram_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Meta Instagram media id
    ig_media_id = Column(String(64), nullable=False, index=True)

    permalink = Column(String(2048), nullable=True)
    caption = Column(Text, nullable=True)

    # VIDEO | IMAGE | CAROUSEL_ALBUM
    media_type = Column(String(50), nullable=True, index=True)
    # REELS | FEED | STORY | ...
    product_type = Column(String(50), nullable=True, index=True)

    thumbnail_url = Column(String(2048), nullable=True)
    media_url = Column(String(2048), nullable=True)  # может протухать

    published_at = Column(DateTime(timezone=True), nullable=True, index=True)

    # basic metrics from media object
    like_count = Column(BigInteger, nullable=True, default=0)
    comments_count = Column(BigInteger, nullable=True, default=0)

    # insights: plays, reach, shares, saved, total_interactions, watch time...
    insights = Column(JSON, nullable=True)
    # полный raw media item (+ insights raw)
    raw_payload = Column(JSON, nullable=True)

    # удобные денормализованные поля из insights
    plays = Column(BigInteger, nullable=True)
    reach = Column(BigInteger, nullable=True)
    shares = Column(BigInteger, nullable=True)
    saves = Column(BigInteger, nullable=True)
    total_interactions = Column(BigInteger, nullable=True)
    avg_watch_time = Column(Float, nullable=True)

    last_synced_at = Column(DateTime(timezone=True), nullable=True)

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

    workspace = relationship("Workspace", back_populates="instagram_media")
    instagram_account = relationship(
        "InstagramAccount",
        back_populates="media_items",
    )
    # ToDo 12.3: сценарии, привязанные к этому media
    generated_scripts = relationship(
        "GeneratedScript",
        back_populates="instagram_media",
        foreign_keys="GeneratedScript.instagram_media_id",
    )