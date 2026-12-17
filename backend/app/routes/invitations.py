
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DBSession

from app.db.database import get_db
from app.schemas.schema import AcceptInvitationRequest
from app.dependencies.authentication import set_rls_context
from app.services.invitation_service import accept_invitation


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["07. User & Invitations"],
)


@router.post("/accept-invitation")
def accept_invitation_route(
    data: AcceptInvitationRequest,
    db: DBSession = Depends(get_db),
):
    # Invitation acceptance is a public token-based operation.
    # It does not authenticate the invited user yet.
    set_rls_context(
        db,
        auth_lookup=True,
    )

    return accept_invitation(db, data)
