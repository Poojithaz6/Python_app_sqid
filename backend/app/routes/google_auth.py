from fastapi import APIRouter, Depends, HTTPException
from urllib.parse import urlencode
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.dependencies.authentication import set_rls_context
from app.integrations.google_oauth import create_google_login_url, verify_google_callback, find_existing_google_user
from app.services.otp_service import create_otp_challenge
from app.models.model import OAuthIdentity
from app.core.config import FRONTEND_URL

router = APIRouter(prefix="/api/v1/auth", tags=["06. Google OAuth 2.0 / OIDC"])
legacy_router = APIRouter(tags=["06. Google OAuth 2.0 / OIDC"])


@router.get("/google")
@legacy_router.get("/auth/google", include_in_schema=False)
def google_login(db: Session = Depends(get_db)):
    return RedirectResponse(create_google_login_url(db), status_code=302)


@router.get("/google/callback")
@legacy_router.get("/auth/google/callback", include_in_schema=False)
async def google_callback(code: str, state: str, db: Session = Depends(get_db)):
    set_rls_context(db, auth_lookup=True)
    claims = await verify_google_callback(code=code, state=state, db=db)
    user = find_existing_google_user(db, claims["email"])
    identity = db.query(OAuthIdentity).filter(OAuthIdentity.provider == "google", OAuthIdentity.issuer == "https://accounts.google.com", OAuthIdentity.subject == claims["google_subject"]).first()
    if identity and identity.user_id != user.id:
        raise HTTPException(403, "Google identity is linked to another Snip account")
    if not identity:
        db.add(OAuthIdentity(user_id=user.id, provider="google", issuer="https://accounts.google.com", subject=claims["google_subject"]))
        db.commit()
    create_otp_challenge(db, user, "google_login")
    # Frontend receives only the email and then submits the SNIP OTP; no Google token is exposed.
    return RedirectResponse(f"{FRONTEND_URL.rstrip('/')}/verify-otp?{urlencode({'email': user.email, 'method': 'google'})}", status_code=302)
