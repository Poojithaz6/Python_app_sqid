
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DBSession

from app.db.database import get_db

from app.integrations.google_oauth import (
    create_google_login_url,
    verify_google_callback,
)


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Google Authentication"],
)
#login
@router.get("/google")
def google_login():
    return create_google_login_url()
#callback
@router.get("/google/callback")
def google_callback(
    code: str,
    state: str,
    db: DBSession = Depends(get_db),
):
    return verify_google_callback(
        code=code,
        state=state,
        db=db,
    )
