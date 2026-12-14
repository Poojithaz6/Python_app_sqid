
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session as DBSession

from app.models.model import User, Session as DBSessionModel
from app.core.constants import SESSION_MINUTES
from app.core.security import create_access_token, hash_token


def now_utc():
    """Return the current time in UTC."""
    return datetime.now(timezone.utc)


def user_data(user: User):
    """Return safe user details for API responses."""
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
    }


def create_session(db: DBSession, user: User):
    """Create a SNIP access token and save its session in the database."""

    token = create_access_token(
        user_id=str(user.id),
        tenant_id=str(user.tenant_id),
        expires_minutes=SESSION_MINUTES,
    )

    current_time = now_utc()

    login_session = DBSessionModel(
        user_id=user.id,
        session_token_hash=hash_token(token),
        last_activity_at=current_time,
        expires_at=current_time + timedelta(minutes=SESSION_MINUTES),
    )

    db.add(login_session)
    db.commit()

    return token
