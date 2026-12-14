
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DBSession

from app.db.database import get_db
from app.models.model import Invitation, User
from app.schemas.schema import AcceptInvitationRequest

from app.core.security import hash_token, hash_password
from app.services.password_service import check_password
from app.services.auth_service import now_utc

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["07. User & Invitations"],
)

@router.post("/accept-invitation")
def accept_invitation(
    data: AcceptInvitationRequest,
    db: DBSession = Depends(get_db),
):
    check_password(data.password)

    invitation = (
        db.query(Invitation)
        .filter(Invitation.token_hash == hash_token(data.token))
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
        raise HTTPException(400, "User invitation is no longer valid")

    user.password_hash = hash_password(data.password)
    user.status = "active"
    user.email_verified_at = now_utc()
    invitation.accepted_at = now_utc()
    db.commit()
    return {"message": "Invitation accepted. You can now log in"}
