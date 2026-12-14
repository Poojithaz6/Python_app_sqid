from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.dependencies.authentication import get_auth_context
from app.core.security import check_user_creation_permission
from app.schemas.schema import CreateUserRequest
from app.services.invitation_service import create_invitation

router = APIRouter(
    prefix="/api/v1/users",
    tags=["07. User & Invitations"],
)


@router.post("", status_code=201)
def create_user(
    data: CreateUserRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, login_session = auth

    check_user_creation_permission(
        current_user.role,
        data.role.value,
    )

    return create_invitation(db, current_user, data)