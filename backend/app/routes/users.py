
from datetime import timedelta
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.dependencies.authentication import get_auth_context
from app.models.model import (
    User,
    Invitation,
    Session as DBSessionModel,
    AuthChallenge,
)
from app.schemas.schema import CreateUserRequest
from app.services.invitation_service import (
    create_invitation,
    resend_invitation,
    revoke_invitation,
)
from app.services.auth_service import now_utc
from app.core.security import generate_token, hash_token
from app.core.config import FRONTEND_URL
from app.integrations.email_service import send_password_reset_email
from app.core.constants import RESET_TOKEN_MINUTES


router = APIRouter(
    prefix="/api/v1/users",
    tags=["07. User Management"],
)


def require_admin(actor: User):
    if actor.role != "Admin":
        raise HTTPException(
            status_code=403,
            detail="Only Admins can perform this action",
        )


@router.post("", status_code=201)
def create_user(
    data: CreateUserRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    return create_invitation(db, actor, data)


@router.get("")
def list_users(
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_admin(actor)

    rows = (
        db.query(User)
        .filter(User.tenant_id == actor.tenant_id)
        .order_by(User.created_at.desc())
        .all()
    )

    result = []

    for target in rows:
        latest = (
            db.query(Invitation)
            .filter(
                Invitation.user_id == target.id,
                Invitation.tenant_id == actor.tenant_id,
            )
            .order_by(Invitation.created_at.desc())
            .first()
        )

        display_status = target.status

        if target.status == "pending_confirmation" and latest:
            expiry = latest.expires_at

            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=now_utc().tzinfo)

            if latest.revoked_at:
                display_status = "Invite revoked"
            elif latest.accepted_at:
                display_status = "Active"
            elif expiry <= now_utc():
                display_status = "Invite expired"
            else:
                display_status = "Invite sent"

        result.append(
            {
                "id": str(target.id),
                "full_name": target.full_name,
                "email": target.email,
                "role": target.role,
                "status": display_status,
            }
        )

    return result


@router.post("/{user_id}/resend-invitation")
def resend(
    user_id: str,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    return resend_invitation(db, actor, user_id)


@router.post("/{user_id}/revoke-invitation")
def revoke(
    user_id: str,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    return revoke_invitation(db, actor, user_id)


@router.patch("/{user_id}/status")
def change_user_status(
    user_id: str,
    data: dict,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_admin(actor)

    try:
        target_id = UUID(str(user_id))
    except ValueError:
        raise HTTPException(422, "Invalid user ID")

    status = data.get("status")

    if status not in ("active", "disabled"):
        raise HTTPException(
            422,
            "Status must be active or disabled",
        )

    target = (
        db.query(User)
        .filter(
            User.id == target_id,
            User.tenant_id == actor.tenant_id,
        )
        .first()
    )

    if not target:
        raise HTTPException(404, "User not found")

    if target.id == actor.id and status == "disabled":
        raise HTTPException(
            400,
            "You cannot disable your own account",
        )

    if target.status == "pending_confirmation" and status == "active":
        raise HTTPException(
            409,
            "A pending user must accept their invitation before activation",
        )

    target.status = status

    if status == "disabled":
        current_time = now_utc()

        # Preserve the user and their links, but revoke their sessions.
        db.query(DBSessionModel).filter(
            DBSessionModel.user_id == target.id,
            DBSessionModel.revoked_at.is_(None),
        ).update(
            {"revoked_at": current_time},
            synchronize_session=False,
        )

        db.query(Invitation).filter(
            Invitation.user_id == target.id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        ).update(
            {
                "revoked_at": current_time,
                "revoked_reason": "User disabled",
            },
            synchronize_session=False,
        )

    db.commit()

    return {
        "message": f"User {status}",
        "user_id": str(target.id),
        "status": target.status,
    }


@router.post("/{user_id}/send-reset-link")
def send_reset_link(
    user_id: str,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_admin(actor)

    try:
        target_id = UUID(str(user_id))
    except ValueError:
        raise HTTPException(422, "Invalid user ID")

    target = (
        db.query(User)
        .filter(
            User.id == target_id,
            User.tenant_id == actor.tenant_id,
            User.status == "active",
        )
        .first()
    )

    if not target:
        raise HTTPException(404, "Active user not found")

    current_time = now_utc()
    raw_token = generate_token()

    # Revoke previous unused password-reset links.
    db.query(AuthChallenge).filter(
        AuthChallenge.user_id == target.id,
        AuthChallenge.purpose == "password_reset",
        AuthChallenge.consumed_at.is_(None),
        AuthChallenge.revoked_at.is_(None),
    ).update(
        {"revoked_at": current_time},
        synchronize_session=False,
    )

    challenge = AuthChallenge(
        user_id=target.id,
        purpose="password_reset",
        token_hash=hash_token(raw_token),
        expires_at=current_time + timedelta(minutes=RESET_TOKEN_MINUTES),
        attempts=0,
    )

    db.add(challenge)
    db.commit()

    link = (
        f"{FRONTEND_URL.rstrip('/')}/reset-password?"
        f"{urlencode({'token': raw_token})}"
    )

    try:
        send_password_reset_email(target.email, link)
    except Exception as exc:
        raise HTTPException(
            502,
            "Could not send password reset email",
        ) from exc

    return {"message": "Password reset link sent"}


@router.patch("/{user_id}/role")
def change_user_role(
    user_id: str,
    data: dict,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_admin(actor)

    try:
        target_id = UUID(str(user_id))
    except ValueError:
        raise HTTPException(422, "Invalid user ID")

    role = data.get("role")

    if role not in ("Coordinator", "Member", "Viewer"):
        raise HTTPException(
            422,
            "Role must be Coordinator, Member, or Viewer",
        )

    target = (
        db.query(User)
        .filter(
            User.id == target_id,
            User.tenant_id == actor.tenant_id,
        )
        .first()
    )

    if not target:
        raise HTTPException(404, "User not found")

    if target.role == "Admin":
        raise HTTPException(
            403,
            "This endpoint cannot change an Admin role",
        )

    target.role = role
    db.commit()

    return {
        "message": "User role updated",
        "user_id": str(target.id),
        "role": target.role,
    }
