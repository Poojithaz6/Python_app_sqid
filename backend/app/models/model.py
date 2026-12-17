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
    ForeignKeyConstraint,
    Text,
    func,
    and_,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, foreign

from app.db.database import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_name = Column(String(100), nullable=False)
    domain = Column(String(255), unique=True, nullable=False)
    status = Column(String(30), default="pending_verify", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="tenant")
    workspaces = relationship("Workspace", back_populates="tenant")


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('Admin', 'Coordinator', 'Member', 'Viewer')",
            name="check_valid_user_role",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_user_tenant_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String, nullable=True)
    role = Column(String(30), nullable=False)
    status = Column(String(30), default="pending_confirmation", nullable=False)
    terms_accepted_at = Column(DateTime(timezone=True), nullable=True)
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    tenant = relationship("Tenant", back_populates="users")
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    auth_challenges = relationship("AuthChallenge", back_populates="user", cascade="all, delete-orphan")
    oauth_identities = relationship("OAuthIdentity", back_populates="user", cascade="all, delete-orphan")

    created_workspaces = relationship(
        "Workspace",
        back_populates="creator",
        primaryjoin=lambda: and_(
            User.tenant_id == Workspace.tenant_id,
            User.id == foreign(Workspace.created_by),
        ),
    )

    workspace_memberships = relationship(
        "WorkspaceMember",
        back_populates="user",
        primaryjoin=lambda: and_(
            User.tenant_id == WorkspaceMember.tenant_id,
            User.id == foreign(WorkspaceMember.user_id),
        ),
    )

    created_links = relationship(
        "Link",
        back_populates="creator",
        primaryjoin=lambda: and_(
            User.tenant_id == Link.tenant_id,
            User.id == foreign(Link.created_by),
        ),
    )


class Workspace(Base):
    __tablename__ = "workspaces"

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_workspace_tenant_name"),
        UniqueConstraint("tenant_id", "id", name="uq_workspace_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_workspace_creator_tenant",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(30), default="active", nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    tenant = relationship("Tenant", back_populates="workspaces")

    creator = relationship(
        "User",
        back_populates="created_workspaces",
        primaryjoin=lambda: and_(
            Workspace.tenant_id == User.tenant_id,
            foreign(Workspace.created_by) == User.id,
        ),
    )

    members = relationship(
        "WorkspaceMember",
        back_populates="workspace",
        primaryjoin=lambda: and_(
            Workspace.id == foreign(WorkspaceMember.workspace_id),
            Workspace.tenant_id == WorkspaceMember.tenant_id,
        ),
        cascade="all, delete-orphan",
    )

    links = relationship(
        "Link",
        back_populates="workspace",
        primaryjoin=lambda: and_(
            Workspace.id == foreign(Link.workspace_id),
            Workspace.tenant_id == Link.tenant_id,
        ),
    )


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"

    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["workspaces.tenant_id", "workspaces.id"],
            ondelete="CASCADE",
            name="fk_membership_workspace_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            ondelete="CASCADE",
            name="fk_membership_user_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "added_by"],
            ["users.tenant_id", "users.id"],
            name="fk_membership_added_by_tenant",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    workspace_id = Column(UUID(as_uuid=True), nullable=False)
    user_id = Column(UUID(as_uuid=True), nullable=False)
    added_by = Column(UUID(as_uuid=True), nullable=False)
    added_at = Column(DateTime(timezone=True), server_default=func.now())

    workspace = relationship(
        "Workspace",
        back_populates="members",
        primaryjoin=lambda: and_(
            WorkspaceMember.workspace_id == Workspace.id,
            WorkspaceMember.tenant_id == Workspace.tenant_id,
        ),
        foreign_keys=lambda: [WorkspaceMember.workspace_id],
    )

    user = relationship(
        "User",
        back_populates="workspace_memberships",
        primaryjoin=lambda: and_(
            WorkspaceMember.user_id == User.id,
            WorkspaceMember.tenant_id == User.tenant_id,
        ),
        foreign_keys=lambda: [WorkspaceMember.user_id],
    )


class Link(Base):
    __tablename__ = "links"

    __table_args__ = (
        UniqueConstraint("short_code", name="uq_links_short_code"),
        UniqueConstraint("tenant_id", "id", name="uq_links_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["workspaces.tenant_id", "workspaces.id"],
            name="fk_links_workspace_tenant",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_links_creator_tenant",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False)
    workspace_id = Column(UUID(as_uuid=True), nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=False)
    short_code = Column(String(100), nullable=False)
    destination_url = Column(Text, nullable=False)
    title = Column(String(200), nullable=True)
    tags = Column(Text, nullable=True)
    qr_code_url = Column(Text, nullable=True)
    qr_object_key = Column(String(255), nullable=True)
    qr_svg_object_key = Column(String(255), nullable=True)
    qr_generated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    workspace = relationship(
        "Workspace",
        back_populates="links",
        primaryjoin=lambda: and_(
            Link.workspace_id == Workspace.id,
            Link.tenant_id == Workspace.tenant_id,
        ),
        foreign_keys=lambda: [Link.workspace_id],
    )

    creator = relationship(
        "User",
        back_populates="created_links",
        primaryjoin=lambda: and_(
            Link.created_by == User.id,
            Link.tenant_id == User.tenant_id,
        ),
        foreign_keys=lambda: [Link.created_by],
    )

    shares = relationship("LinkShare", back_populates="link", cascade="all, delete-orphan")
    clicks = relationship("Click", back_populates="link", cascade="all, delete-orphan")


class LinkShare(Base):
    __tablename__ = "link_shares"

    __table_args__ = (
        UniqueConstraint("link_id", "user_id", name="uq_link_share"),
        ForeignKeyConstraint(
            ["tenant_id", "link_id"],
            ["links.tenant_id", "links.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            ondelete="CASCADE",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    link_id = Column(UUID(as_uuid=True), nullable=False)
    user_id = Column(UUID(as_uuid=True), nullable=False)
    shared_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    link = relationship(
        "Link",
        back_populates="shares",
        primaryjoin=lambda: and_(
            LinkShare.link_id == Link.id,
            LinkShare.tenant_id == Link.tenant_id,
        ),
        foreign_keys=lambda: [LinkShare.link_id],
    )

    recipient = relationship(
        "User",
        primaryjoin=lambda: and_(
            LinkShare.user_id == User.id,
            LinkShare.tenant_id == User.tenant_id,
        ),
        foreign_keys=lambda: [LinkShare.user_id],
    )

    sharer = relationship("User", foreign_keys=[shared_by])


class Click(Base):
    __tablename__ = "clicks"

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "link_id"],
            ["links.tenant_id", "links.id"],
            ondelete="CASCADE",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), nullable=False)
    link_id = Column(UUID(as_uuid=True), nullable=False)
    clicked_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    referrer = Column(Text, nullable=True)
    user_agent = Column(String(500), nullable=True)
    ip_hash = Column(String(64), nullable=True)

    link = relationship(
        "Link",
        back_populates="clicks",
        primaryjoin=lambda: and_(
            Click.link_id == Link.id,
            Click.tenant_id == Link.tenant_id,
        ),
        foreign_keys=lambda: [Click.link_id],
    )


class AuthChallenge(Base):
    __tablename__ = "auth_challenges"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    purpose = Column(String(50), nullable=False)
    token_hash = Column(String, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="auth_challenges")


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


class Invitation(Base):
    __tablename__ = "invitations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    invited_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    token_hash = Column(String, unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_reason = Column(String(500), nullable=True)
    resend_count = Column(Integer, default=0, nullable=False)

    invited_user = relationship("User", foreign_keys=[user_id])
    inviter = relationship("User", foreign_keys=[invited_by])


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
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    provider = Column(String(30), nullable=False)
    issuer = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="oauth_identities")


class OAuthTransaction(Base):
    __tablename__ = "oauth_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    state_hash = Column(String, unique=True, nullable=False)
    nonce_hash = Column(String, nullable=False)
    code_verifier_encrypted = Column(String, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    consumed_at = Column(DateTime(timezone=True), nullable=True)


class RateLimit(Base):
    __tablename__ = "rate_limits"

    key = Column(String(255), primary_key=True)
    window_start = Column(DateTime(timezone=True), primary_key=True)
    hits = Column(Integer, nullable=False, default=1)


Index("ix_users_tenant_id", User.tenant_id)
Index("ix_sessions_user_id", Session.user_id)
Index("ix_auth_challenges_user_purpose", AuthChallenge.user_id, AuthChallenge.purpose)
Index("ix_invitations_tenant_id", Invitation.tenant_id)
Index("ix_oauth_identity_user_id", OAuthIdentity.user_id)
Index("ix_oauth_transactions_expires_at", OAuthTransaction.expires_at)
Index("ix_link_shares_user_expiry", LinkShare.user_id, LinkShare.expires_at)
Index("ix_clicks_link_clicked_at", Click.link_id, Click.clicked_at)