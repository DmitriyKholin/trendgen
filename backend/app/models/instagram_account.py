from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Text,
    Boolean,
    JSON,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class InstagramAccount(Base):
    """
    Подключённый Instagram Business/Creator аккаунт воркспейса.
    access_token хранится только в зашифрованном виде.
    """

    __tablename__ = "instagram_accounts"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "ig_user_id",
            name="uq_instagram_accounts_workspace_ig_user",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    workspace_id = Column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    connected_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Instagram Graph user id (Business Account id)
    ig_user_id = Column(String(64), nullable=False, index=True)
    username = Column(String(255), nullable=True, index=True)

    # Facebook Page, через которую привязан IG
    page_id = Column(String(64), nullable=True)
    page_name = Column(String(255), nullable=True)

    # encrypted Fernet token
    access_token_encrypted = Column(Text, nullable=False)
    token_type = Column(String(50), nullable=False, default="bearer")
    expires_at = Column(DateTime(timezone=True), nullable=True)
    permissions = Column(JSON, nullable=True)

    profile_picture_url = Column(String(1024), nullable=True)
    followers_count = Column(Integer, nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)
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

    workspace = relationship("Workspace", back_populates="instagram_accounts")
    connected_by = relationship("User")

    media_items = relationship(
        "InstagramMedia",
        back_populates="instagram_account",
        cascade="all, delete-orphan",
    )