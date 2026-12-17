
from datetime import timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.model import User, Tenant, Invitation
from app.core.security import generate_token, hash_token, hash_password
from app.core.config import FRONTEND_URL
from app.core.constants import (
    INVITATION_HOURS,
    ALLOWED_INVITATION_HOURS,
    MAX_INVITATION_RESENDS_PER_DAY,
)
from app.services.auth_service import now_utc
from app.services.password_service import check_password
from app.integrations.email_service import send_invitation_email


def _expiry_time(hours: int):
    return now_utc() + timedelta(hours=hours)


def _invitation_link(raw_token: str):
    return (
        f"{FRONTEND_URL.rstrip('/')}/accept-invitation?"
        f"{urlencode({'token': raw_token})}"
    )


def _send_invitation(user: User, raw_token: str, expiry_hours: int):
    send_invitation_email(
        user.email,
        _invitation_link(raw_token),
        user.role,
        expiry_hours,
    )


def _require_admin(current_user: User):
    if current_user.role != "Admin":
        raise HTTPException(
            status_code=403,
            detail="Only Admins can manage invitations",
        )


def create_invitation(db: Session, current_user: User, data):
    """Create a pending employee account and send its invitation."""

    _require_admin(current_user)

    email = str(data.email).lower().strip()

    if "@" not in email:
        raise HTTPException(422, "Invalid email address")

    domain = email.rsplit("@", 1)[-1]

    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == current_user.tenant_id,
            Tenant.status == "active",
        )
        .first()
    )

    if not tenant:
        raise HTTPException(403, "Company account is unavailable")

    if domain != tenant.domain.lower():
        raise HTTPException(
            400,
            "Employee email must use your company domain",
        )

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Email is already registered")

    role = data.role.value if hasattr(data.role, "value") else str(data.role)

    # Admin accounts are created through company registration,
    # not through employee invitations.
    if role == "Admin":
        raise HTTPException(
            422,
            "An Admin role cannot be assigned through an invitation",
        )

    expiry_hours = getattr(
        data,
        "invitation_expiry_hours",
        INVITATION_HOURS,
    )

    if expiry_hours not in ALLOWED_INVITATION_HOURS:
        raise HTTPException(
            422,
            "Invitation expiry must be 24, 48, or 168 hours",
        )

    current_time = now_utc()
    raw_token = generate_token()

    new_user = User(
        tenant_id=current_user.tenant_id,
        full_name=data.full_name.strip(),
        email=email,
        password_hash=None,
        role=role,
        status="pending_confirmation",
    )

    db.add(new_user)
    db.flush()

    invitation = Invitation(
        tenant_id=current_user.tenant_id,
        user_id=new_user.id,
        invited_by=current_user.id,
        token_hash=hash_token(raw_token),
        expires_at=current_time + timedelta(hours=expiry_hours),
        created_at=current_time,
        resend_count=0,
    )

    db.add(invitation)
    db.commit()
    db.refresh(new_user)

    try:
        _send_invitation(new_user, raw_token, expiry_hours)
    except Exception as exc:
        # The account remains pending. The Admin can resend the invite.
        raise HTTPException(
            status_code=502,
            detail="User was created, but the invitation email could not be sent. Please resend the invitation.",
        ) from exc

    return {
        "message": "Invitation created and email sent",
        "user": {
            "id": str(new_user.id),
            "full_name": new_user.full_name,
            "email": new_user.email,
            "role": new_user.role,
            "status": new_user.status,
        },
        "expires_at": invitation.expires_at.isoformat(),
    }


def resend_invitation(db: Session, current_user: User, user_id: str):
    """Invalidate the previous invitation and issue a new one."""

    _require_admin(current_user)

    try:
        target_id = UUID(str(user_id))
    except ValueError:
        raise HTTPException(422, "Invalid user ID")

    # Lock the user row to avoid simultaneous resend operations.
    target = (
        db.query(User)
        .filter(
            User.id == target_id,
            User.tenant_id == current_user.tenant_id,
        )
        .with_for_update()
        .first()
    )

    if not target:
        raise HTTPException(404, "User not found")

    if target.status != "pending_confirmation":
        raise HTTPException(
            409,
            "Only pending users can receive an invitation",
        )

    previous = (
        db.query(Invitation)
        .filter(
            Invitation.user_id == target.id,
            Invitation.tenant_id == current_user.tenant_id,
        )
        .order_by(Invitation.created_at.desc())
        .with_for_update()
        .first()
    )

    if not previous:
        raise HTTPException(404, "No invitation exists for this user")

    if previous.accepted_at is not None:
        raise HTTPException(409, "Invitation has already been accepted")

    current_time = now_utc()
    cutoff = current_time - timedelta(hours=24)

    # Each resend creates a new invitation row with resend_count > 0.
    # Count those rows from the previous 24 hours.
    resend_count_today = (
        db.query(Invitation)
        .filter(
            Invitation.user_id == target.id,
            Invitation.tenant_id == current_user.tenant_id,
            Invitation.resend_count > 0,
            Invitation.created_at >= cutoff,
        )
        .count()
    )

    if resend_count_today >= MAX_INVITATION_RESENDS_PER_DAY:
        raise HTTPException(
            429,
            "Maximum of five invitation resends per 24 hours reached",
        )

    # Revoke every older invitation that has not been accepted.
    db.query(Invitation).filter(
        Invitation.user_id == target.id,
        Invitation.tenant_id == current_user.tenant_id,
        Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None),
    ).update(
        {
            "revoked_at": current_time,
            "revoked_reason": "Replaced by a new invitation",
        },
        synchronize_session=False,
    )

    # Preserve the originally selected expiry duration where possible.
    old_created = previous.created_at or current_time
    old_expiry = previous.expires_at

    if old_expiry.tzinfo is None:
        old_expiry = old_expiry.replace(tzinfo=timezone.utc)

    if old_created.tzinfo is None:
        old_created = old_created.replace(tzinfo=timezone.utc)

    old_hours = round(
        (old_expiry - old_created).total_seconds() / 3600
    )

    expiry_hours = (
        old_hours
        if old_hours in ALLOWED_INVITATION_HOURS
        else INVITATION_HOURS
    )

    raw_token = generate_token()

    new_invitation = Invitation(
        tenant_id=current_user.tenant_id,
        user_id=target.id,
        invited_by=current_user.id,
        token_hash=hash_token(raw_token),
        expires_at=current_time + timedelta(hours=expiry_hours),
        created_at=current_time,
        resend_count=previous.resend_count + 1,
    )

    db.add(new_invitation)
    db.commit()

    try:
        _send_invitation(target, raw_token, expiry_hours)
    except Exception as exc:
        # The previous link is already invalidated.
        # Re-apply RLS context because db.commit() above ended the transaction.
        if db.bind and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('snip.tenant_id', :tid, true)"),
                {"tid": str(current_user.tenant_id)},
            )
        new_invitation.revoked_at = now_utc()
        new_invitation.revoked_reason = "Email delivery failed"
        db.commit()

        raise HTTPException(
            502,
            "Could not send the new invitation email. Please try again.",
        ) from exc

    return {
        "message": "Invitation resent successfully",
        "user_id": str(target.id),
        "expires_at": new_invitation.expires_at.isoformat(),
    }


def revoke_invitation(db: Session, current_user: User, user_id: str):
    """Revoke all outstanding invitations for a pending user."""

    _require_admin(current_user)

    try:
        target_id = UUID(str(user_id))
    except ValueError:
        raise HTTPException(422, "Invalid user ID")

    target = (
        db.query(User)
        .filter(
            User.id == target_id,
            User.tenant_id == current_user.tenant_id,
        )
        .first()
    )

    if not target:
        raise HTTPException(404, "User not found")

    if target.status != "pending_confirmation":
        raise HTTPException(
            409,
            "Only pending users can have their invitations revoked",
        )

    current_time = now_utc()

    updated = (
        db.query(Invitation)
        .filter(
            Invitation.user_id == target.id,
            Invitation.tenant_id == current_user.tenant_id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .update(
            {
                "revoked_at": current_time,
                "revoked_reason": "Revoked by Admin",
            },
            synchronize_session=False,
        )
    )

    if updated == 0:
        raise HTTPException(
            404,
            "No active invitation exists for this user",
        )

    db.commit()

    return {
        "message": "Invitation revoked successfully",
        "user_id": str(target.id),
    }


def accept_invitation(db: Session, data):
    """Validate an invitation and activate the invited user exactly once."""

    check_password(data.password)

    token_hash = hash_token(data.token)

    # Under PostgreSQL FORCE ROW LEVEL SECURITY, resolve tenant_id first
    # via the SECURITY DEFINER lookup function so we can set snip.tenant_id.
    if db.bind and db.bind.dialect.name == "postgresql":
        lookup = (
            db.execute(
                text("SELECT id, tenant_id FROM snip_invitation_lookup(:token_hash)"),
                {"token_hash": token_hash},
            )
            .mappings()
            .first()
        )
        if not lookup:
            raise HTTPException(404, "Invalid invitation link")

        db.execute(
            text("SELECT set_config('snip.tenant_id', :tid, true)"),
            {"tid": str(lookup["tenant_id"])},
        )

    query = db.query(Invitation).filter(Invitation.token_hash == token_hash)
    if db.bind and db.bind.dialect.name == "postgresql":
        query = query.with_for_update()

    invitation = query.first()

    if not invitation:
        raise HTTPException(404, "Invalid invitation link")

    if invitation.accepted_at is not None:
        raise HTTPException(410, "Invitation has already been used")

    if invitation.revoked_at is not None:
        if invitation.revoked_reason == "Replaced by a new invitation":
            raise HTTPException(410, "Invitation has already been replaced")
        raise HTTPException(410, "Invitation has been revoked")

    expiry = invitation.expires_at

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    current_time = now_utc()

    if current_time >= expiry:
        raise HTTPException(410, "Invitation link has expired")

    user = (
        db.query(User)
        .filter(
            User.id == invitation.user_id,
            User.tenant_id == invitation.tenant_id,
        )
        .with_for_update()
        .first()
    )

    if not user or user.status != "pending_confirmation":
        raise HTTPException(
            410,
            "User invitation is no longer valid",
        )

    user.password_hash = hash_password(data.password)
    user.status = "active"
    user.email_verified_at = current_time
    invitation.accepted_at = current_time

    db.commit()

    return {
        "message": "Invitation accepted. You can now log in"
    }
