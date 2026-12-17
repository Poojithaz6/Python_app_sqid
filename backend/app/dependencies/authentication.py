
from datetime import timezone
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.orm import Session as DBSession

from app.db.database import get_db
from app.models.model import (
    Tenant,
    User,
    Session as DBSessionModel,
)
from app.core.security import verify_access_token, hash_token
from app.services.auth_service import now_utc, SESSION_COOKIE_NAME


bearer = HTTPBearer(auto_error=False)


def set_rls_context(
    db: DBSession,
    auth_signup: bool = False,
    auth_lookup: bool = False,
    password_reset: bool = False,
    user: User = None,
):
    """
    Set PostgreSQL transaction-local RLS context.

    Authentication operations happen before an authenticated user context
    exists. In those cases, the identity settings are deliberately empty.

    For normal authenticated operations, pass the validated User object.

    The third argument to set_config is TRUE, meaning these settings last
    only for the current transaction.
    """

    authentication_mode = (
        auth_signup or auth_lookup or password_reset
    )

    if authentication_mode:
        tenant_id = ""
        user_id = ""
        role = ""

    elif user is not None:
        tenant_id = str(user.tenant_id)
        user_id = str(user.id)
        role = str(user.role)

    else:
        raise ValueError(
            "An authenticated user or an authentication mode is required"
        )

    if db.bind and db.bind.dialect.name != "postgresql":
        return

    db.execute(
        text(
            "SELECT set_config('snip.tenant_id', :value, true)"
        ),
        {"value": tenant_id},
    )

    db.execute(
        text(
            "SELECT set_config('snip.user_id', :value, true)"
        ),
        {"value": user_id},
    )

    db.execute(
        text(
            "SELECT set_config('snip.role', :value, true)"
        ),
        {"value": role},
    )


def get_auth_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: DBSession = Depends(get_db),
):
    """
    Authenticate a request using:

    1. The signed SNIP access token (Bearer header or httpOnly cookie).
    2. The corresponding active database session.
    3. The current user and tenant status.

    RLS context is applied transaction-locally after authentication.
    """

    token = None
    if credentials is not None and credentials.credentials:
        token = credentials.credentials
    else:
        token = request.cookies.get(SESSION_COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    # 1. Validate the access token.
    try:
        payload = verify_access_token(token)

        user_id = UUID(payload["sub"])
        tenant_id = UUID(payload["tenant_id"])

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid access token",
        )

    current_time = now_utc()

    # 2. Find the corresponding database session.
    login_session = (
        db.query(DBSessionModel)
        .filter(
            DBSessionModel.session_token_hash == hash_token(token),
            DBSessionModel.user_id == user_id,
        )
        .first()
    )

    if (
        not login_session
        or login_session.revoked_at is not None
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or revoked session",
        )

    # 3. Check session expiry.
    expiry = login_session.expires_at

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if current_time >= expiry:
        login_session.revoked_at = current_time
        db.commit()

        raise HTTPException(
            status_code=401,
            detail="Session expired. Please log in again",
        )

    # 4. Check that the user is still active.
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

        raise HTTPException(
            status_code=401,
            detail="User account is unavailable",
        )

    # 5. Check that the tenant is still active.
    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == user.tenant_id,
        )
        .first()
    )

    if not tenant or tenant.status != "active":
        login_session.revoked_at = current_time
        db.commit()

        raise HTTPException(
            status_code=403,
            detail="Company account is unavailable",
        )

    # 6. Set RLS context for this authenticated user.
    set_rls_context(
        db=db,
        user=user,
    )

    # 7. Update session activity without committing.
    login_session.last_activity_at = current_time
    db.flush()

    return user, login_session
