
from uuid import UUID
from datetime import timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session as DBSession

from app.db.database import get_db

from app.models.model import Tenant, User, Session as DBSessionModel

from app.core.security import verify_access_token, hash_token

from app.services.auth_service import now_utc


bearer = HTTPBearer()


def get_auth_context(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: DBSession = Depends(get_db),
):
    """Validate the access token and its corresponding database session."""

    token = credentials.credentials

    try:
        payload = verify_access_token(token)
        user_id = UUID(payload["sub"])
        tenant_id = UUID(payload["tenant_id"])
    except Exception:
        raise HTTPException(401, "Invalid access token")

    login_session = (
        db.query(DBSessionModel)
        .filter(
            DBSessionModel.session_token_hash == hash_token(token),
            DBSessionModel.user_id == user_id,
        )
        .first()
    )

    current_time = now_utc()

    if not login_session or login_session.revoked_at is not None:
        raise HTTPException(401, "Invalid or revoked session")

    expiry = login_session.expires_at

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if current_time >= expiry:
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(401, "Session expired. Please log in again")

    user = (
        db.query(User)
        .filter(
            User.id == user_id,
            User.tenant_id == tenant_id,
        )
        .first()
    )

    if not user or user.status != "active":
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(403, "User account is unavailable")

    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == user.tenant_id)
        .first()
    )

    if not tenant or tenant.status != "active":
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(403, "Workspace is unavailable")

    login_session.last_activity_at = current_time
    db.commit()

    return user, login_session
