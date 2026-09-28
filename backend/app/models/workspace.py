import enum
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Enum, func
from sqlalchemy.orm import relationship
from app.db.database import Base

class RoleEnum(str, enum.Enum):
    owner = "owner"
    admin = "admin"
    editor = "editor"
    viewer = "viewer"

class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Связи
    workspaces = relationship("Workspace", back_populates="organization", cascade="all, delete-orphan")

class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Связи
    organization = relationship("Organization", back_populates="workspaces")
    members = relationship("WorkspaceMember", back_populates="workspace", cascade="all, delete-orphan")
    brand_profiles = relationship("BrandProfile", back_populates="workspace", cascade="all, delete-orphan")
    trend_items = relationship("TrendItem", back_populates="workspace", cascade="all, delete-orphan")
    media_assets = relationship("MediaAsset", back_populates="workspace", cascade="all, delete-orphan")
    generated_scripts = relationship(
        "GeneratedScript",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    instagram_accounts = relationship(
        "InstagramAccount",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    instagram_media = relationship(
        "InstagramMedia",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    content_plan_items = relationship(
        "ContentPlanItem",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    settings = relationship(
        "WorkspaceSettings",
        back_populates="workspace",
        uselist=False,
        cascade="all, delete-orphan",
    )

class WorkspaceMember(Base):
    __tablename__ = "workspace_members"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.viewer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Связи
    user = relationship("User")
    workspace = relationship("Workspace", back_populates="members")