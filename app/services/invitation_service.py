
from datetime import timedelta
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.model import User, Tenant, Invitation
from app.core.security import (
    generate_token,
    hash_token,
    hash_password,
)
from app.core.config import FRONTEND_URL
from app.core.constants import INVITATION_HOURS
from app.services.auth_service import now_utc
from app.services.password_service import check_password
from app.integrations.email_service import send_invitation_email


def create_invitation(
    db: Session,
    current_user: User,
    data,
):
    """
    Create an employee account and send an invitation link.
    """

    email = str(data.email).lower().strip()
    domain = email.split("@")[-1]

    # Check that the current user's workspace exists.
    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == current_user.tenant_id)
        .first()
    )

    if not tenant or domain != tenant.domain:
        raise HTTPException(
            400,
            "Employee email must use your company domain",
        )

    # Prevent duplicate accounts.
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Email is already registered")

    # Create the employee without a password.
    new_user = User(
        tenant_id=current_user.tenant_id,
        full_name=data.full_name.strip(),
        email=email,
        password_hash=None,
        role=data.role.value,
        status="pending_confirmation",
    )

    db.add(new_user)
    db.flush()

    # Generate a raw invitation token.
    raw_token = generate_token()

    expiry = now_utc() + timedelta(hours=INVITATION_HOURS)

    # Store only the hashed token in the database.
    invitation = Invitation(
        tenant_id=current_user.tenant_id,
        user_id=new_user.id,
        invited_by=current_user.id,
        token_hash=hash_token(raw_token),
        expires_at=expiry,
    )

    db.add(invitation)
    db.commit()
    db.refresh(new_user)

    # Send the raw token through the frontend link.
    invitation_link = (
        f"{FRONTEND_URL}/accept-invitation?"
        f"{urlencode({'token': raw_token})}"
    )

    try:
        send_invitation_email(
            new_user.email,
            invitation_link,
            new_user.role,
            INVITATION_HOURS,
        )
    except Exception:
        raise HTTPException(
            502,
            "User was created, but the invitation email could not be sent",
        )

    return {
        "message": "Invitation created and email sent",
        "user": {
            "id": str(new_user.id),
            "full_name": new_user.full_name,
            "email": new_user.email,
            "role": new_user.role,
            "status": new_user.status,
        },
        "expires_at": expiry.isoformat(),
    }


def accept_invitation(
    db: Session,
    data,
):
    """
    Validate an invitation link and allow the employee to set a password.
    """

    check_password(data.password)

    invitation = (
        db.query(Invitation)
        .filter(
            Invitation.token_hash == hash_token(data.token)
        )
        .first()
    )

    if not invitation:
        raise HTTPException(400, "Invalid invitation link")

    if invitation.accepted_at is not None:
        raise HTTPException(400, "Invitation has already been used")

    if invitation.revoked_at is not None:
        raise HTTPException(400, "Invitation has been revoked")

    expiry = invitation.expires_at

    if expiry.tzinfo is None:
        from datetime import timezone
        expiry = expiry.replace(tzinfo=timezone.utc)

    if now_utc() >= expiry:
        raise HTTPException(400, "Invitation link has expired")

    user = (
        db.query(User)
        .filter(
            User.id == invitation.user_id,
            User.tenant_id == invitation.tenant_id,
        )
        .first()
    )

    if not user or user.status != "pending_confirmation":
        raise HTTPException(
            400,
            "User invitation is no longer valid",
        )

    user.password_hash = hash_password(data.password)
    user.status = "active"
    user.email_verified_at = now_utc()
    invitation.accepted_at = now_utc()

    db.commit()

    return {
        "message": "Invitation accepted. You can now log in"
    }
