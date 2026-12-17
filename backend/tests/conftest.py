import os
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure required env defaults exist if imported in clean CI environments
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-for-unit-tests-only-123456")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("FERNET_KEY", "cAeAkp21N7O1eCS6SKTykAWRlf_GnXYbS3QHb66B3Ok=")
os.environ.setdefault("SNIP_PUBLIC_BASE_URL", "https://snip.to")
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")
os.environ.setdefault("MINIO_ACCESS_KEY", "minioadmin")
os.environ.setdefault("MINIO_SECRET_KEY", "minioadmin")
os.environ.setdefault("MINIO_BUCKET", "snip-uploads")
os.environ.setdefault("MINIO_PUBLIC_BASE_URL", "https://cdn.snip.to")

from app.core.security import hash_password  # noqa: E402
from app.db.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.model import (  # noqa: E402
    Invitation,
    Tenant,
    User,
    Workspace,
    WorkspaceMember,
)
from app.services.auth_service import create_session, now_utc  # noqa: E402


class InMemoryMinioMock:
    """In-memory MinIO client double for unit/integration tests without Docker MinIO."""

    def __init__(self):
        self.buckets: set[str] = set()
        self.objects: dict[tuple[str, str], dict] = {}

    def bucket_exists(self, bucket_name: str) -> bool:
        return bucket_name in self.buckets

    def make_bucket(self, bucket_name: str) -> None:
        self.buckets.add(bucket_name)

    def put_object(self, bucket_name: str, object_name: str, data, length: int, content_type: str):
        if bucket_name not in self.buckets:
            raise RuntimeError(f"NoSuchBucket: {bucket_name}")
        raw = data.read()
        self.objects[(bucket_name, object_name)] = {
            "data": raw,
            "length": length,
            "content_type": content_type,
        }

    def get_object(self, bucket_name: str, object_name: str):
        key = (bucket_name, object_name)
        if key not in self.objects:
            raise RuntimeError(f"NoSuchKey: {object_name}")
        payload = self.objects[key]["data"]
        resp = MagicMock()
        resp.read.return_value = payload
        return resp


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def fake_minio(monkeypatch):
    mock_client = InMemoryMinioMock()
    monkeypatch.setattr("app.services.qr_service.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.integrations.minio_client.get_minio_client", lambda: mock_client)
    return mock_client


@pytest.fixture()
def sent_emails(monkeypatch):
    emails = []

    def _capture_send_email(to_email: str, subject: str, body: str):
        emails.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setattr("app.integrations.email_service.send_email", _capture_send_email)
    return emails


@pytest.fixture()
def client(db_session, fake_minio, sent_emails):
    def _override_get_db():
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_company_a(db_session):
    """Create Tenant A with Admin, Coordinator, Member 1, Member 2, Viewer, and Workspace."""
    tenant = Tenant(workspace_name="Acme Corp", domain="acme.com", status="active")
    db_session.add(tenant)
    db_session.flush()

    pw_hash = hash_password("Snip@Secure123")
    now = now_utc()

    admin = User(
        tenant_id=tenant.id,
        full_name="Admin Acme",
        email="admin@acme.com",
        password_hash=pw_hash,
        role="Admin",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    coordinator = User(
        tenant_id=tenant.id,
        full_name="Coordinator Acme",
        email="coord@acme.com",
        password_hash=pw_hash,
        role="Coordinator",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    member1 = User(
        tenant_id=tenant.id,
        full_name="Member One",
        email="member1@acme.com",
        password_hash=pw_hash,
        role="Member",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    member2 = User(
        tenant_id=tenant.id,
        full_name="Member Two",
        email="member2@acme.com",
        password_hash=pw_hash,
        role="Member",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    viewer = User(
        tenant_id=tenant.id,
        full_name="Viewer Acme",
        email="viewer@acme.com",
        password_hash=pw_hash,
        role="Viewer",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    db_session.add_all([admin, coordinator, member1, member2, viewer])
    db_session.flush()

    workspace = Workspace(
        tenant_id=tenant.id,
        name="Marketing",
        description="Company A workspace",
        status="active",
        created_by=coordinator.id,
    )
    db_session.add(workspace)
    db_session.flush()

    for user in (coordinator, member1, member2):
        db_session.add(
            WorkspaceMember(
                tenant_id=tenant.id,
                workspace_id=workspace.id,
                user_id=user.id,
                added_by=coordinator.id,
            )
        )
    db_session.commit()

    return {
        "tenant": tenant,
        "admin": admin,
        "coordinator": coordinator,
        "member1": member1,
        "member2": member2,
        "viewer": viewer,
        "workspace": workspace,
        "tokens": {
            "admin": create_session(db_session, admin),
            "coordinator": create_session(db_session, coordinator),
            "member1": create_session(db_session, member1),
            "member2": create_session(db_session, member2),
            "viewer": create_session(db_session, viewer),
        },
    }


@pytest.fixture()
def admin_token(seeded_company_a):
    return seeded_company_a["tokens"]["admin"]


@pytest.fixture()
def invited_user(db_session, seeded_company_a):
    pending = User(
        tenant_id=seeded_company_a["tenant"].id,
        full_name="Invited User",
        email="invited@acme.com",
        password_hash=None,
        role="Member",
        status="pending_confirmation",
    )
    db_session.add(pending)
    db_session.flush()

    invite = Invitation(
        tenant_id=seeded_company_a["tenant"].id,
        user_id=pending.id,
        invited_by=seeded_company_a["admin"].id,
        token_hash="initial-hash",
        expires_at=now_utc() + __import__("datetime").timedelta(hours=24),
        resend_count=0,
    )
    db_session.add(invite)
    db_session.commit()
    return pending


@pytest.fixture()
def user_id(seeded_company_a):
    return str(seeded_company_a["member2"].id)


@pytest.fixture()
def user_token(seeded_company_a):
    return seeded_company_a["tokens"]["member2"]
