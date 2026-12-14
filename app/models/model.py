
import uuid

from sqlalchemy import (
    Column,
    String,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    UniqueConstraint,
    CheckConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


# --------------------------------------------------
# TENANT / WORKSPACE
# --------------------------------------------------

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_name = Column(String(100), nullable=False)
    domain = Column(String(255), unique=True, nullable=False)

    status = Column(String(30), default="pending_verify", nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="tenant")


# --------------------------------------------------
# USER
# --------------------------------------------------

class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('Admin', 'Coordinator', 'Member', 'Viewer')",
            name="check_valid_user_role",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    tenant_id = Column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id"),
        nullable=False,
    )

    full_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False)

    password_hash = Column(String, nullable=True)

    role = Column(String(30), nullable=False)

    status = Column(
        String(30),
        default="pending_confirmation",
        nullable=False,
    )

    terms_accepted_at = Column(DateTime(timezone=True), nullable=True)
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    tenant = relationship("Tenant", back_populates="users")
    sessions = relationship("Session", back_populates="user")
    auth_challenges = relationship("AuthChallenge", back_populates="user")


# --------------------------------------------------
# OTP CHALLENGES
# --------------------------------------------------

class AuthChallenge(Base):
    __tablename__ = "auth_challenges"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )

    purpose = Column(String(50), nullable=False)
    token_hash = Column(String, nullable=False)

    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempts = Column(Integer, default=0, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="auth_challenges")


# --------------------------------------------------
# USER SESSIONS
# --------------------------------------------------

class Session(Base):
    __tablename__ = "sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )

    session_token_hash = Column(String, unique=True, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_activity_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="sessions")


# --------------------------------------------------
# EMPLOYEE INVITATIONS
# --------------------------------------------------

class Invitation(Base):
    __tablename__ = "invitations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    tenant_id = Column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id"),
        nullable=False,
    )

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )

    invited_by = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )

    token_hash = Column(String, unique=True, nullable=False)

    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_reason = Column(String(500), nullable=True)

    resend_count = Column(Integer, default=0, nullable=False)


# --------------------------------------------------
# GOOGLE OIDC IDENTITY
# --------------------------------------------------

class OAuthIdentity(Base):
    __tablename__ = "oauth_identities"

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "issuer",
            "subject",
            name="uq_oauth_provider_issuer_subject",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )

    provider = Column(String(30), nullable=False)
    issuer = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")


# --------------------------------------------------
# TEMPORARY GOOGLE OIDC LOGIN TRANSACTION
# --------------------------------------------------

class OAuthTransaction(Base):
    __tablename__ = "oauth_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    state_hash = Column(String, unique=True, nullable=False)
    nonce_hash = Column(String, nullable=False)

    # Store the encrypted PKCE verifier, never the plain verifier.
    code_verifier_encrypted = Column(String, nullable=False)

    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    consumed_at = Column(DateTime(timezone=True), nullable=True)


# --------------------------------------------------
# INDEXES
# --------------------------------------------------

Index("ix_users_tenant_id", User.tenant_id)
Index("ix_sessions_user_id", Session.user_id)
Index("ix_auth_challenges_user_purpose", AuthChallenge.user_id, AuthChallenge.purpose)
Index("ix_invitations_tenant_id", Invitation.tenant_id)
Index("ix_oauth_identity_user_id", OAuthIdentity.user_id)
Index("ix_oauth_transactions_expires_at", OAuthTransaction.expires_at)
