import uuid

from sqlalchemy import (
    Column, String, Boolean, DateTime,
    ForeignKey, func, Index
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_name = Column(String(100), nullable=False)
    domain = Column(String(255), unique=True, nullable=False)
    status = Column(String(30), default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="tenant")


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)

    full_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False)

    password_hash = Column(String, nullable=True)
    temp_password_hash = Column(String, nullable=True)
    temp_password_expires_at = Column(DateTime(timezone=True), nullable=True)

    must_change_password = Column(Boolean, default=False, nullable=False)

    role = Column(String(30), nullable=False)
    status = Column(String(30), default="pending_confirmation", nullable=False)

    terms_accepted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    tenant = relationship("Tenant", back_populates="users")
    sessions = relationship("Session", back_populates="user")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    session_token_hash = Column(String, unique=True, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_activity_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="sessions")


Index("ix_users_tenant_id", User.tenant_id)
Index("ix_sessions_user_id", Session.user_id)
