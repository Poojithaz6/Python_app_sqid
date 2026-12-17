from datetime import timedelta, timezone
from urllib.parse import urlencode
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession
from app.db.database import get_db
from app.models.model import Tenant, User, Session as DBSessionModel, AuthChallenge
from app.schemas.schema import (RegisterRequest, LoginRequest, RequestOTPRequest, VerifyOTPRequest,
                                ChangePasswordRequest, ForgotPasswordRequest, ResetPasswordRequest, Role)
from app.core.security import hash_password, verify_password, generate_token, hash_token
from app.core.config import FRONTEND_URL
from app.core.constants import PERSONAL_DOMAINS, RESET_TOKEN_MINUTES
from app.services.auth_service import now_utc, user_data, create_session, set_session_cookie, clear_session_cookie
from app.services.otp_service import create_otp_challenge, verify_otp_challenge
from app.services.password_service import check_password
from app.services.rate_limit_service import check_auth_rate_limit
from app.integrations.email_service import send_password_reset_email
from app.dependencies.authentication import get_auth_context, set_rls_context

router = APIRouter(prefix="/api/v1/auth", tags=["01. Authentication"])


@router.post("/register", status_code=201, tags=["01. Registration"])
def register(data: RegisterRequest, db: DBSession = Depends(get_db)):
    set_rls_context(db, auth_signup=True, auth_lookup=True)
    email = str(data.email).lower().strip(); domain = email.rsplit("@", 1)[-1]
    if domain in PERSONAL_DOMAINS:
        raise HTTPException(400, "Please use your company email")
    if db.query(Tenant).filter(Tenant.domain == domain).first():
        raise HTTPException(409, "This company domain is already registered. Please ask your company admin for an invitation.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Email is already registered")
    check_password(data.password, email)
    tenant = Tenant(workspace_name=data.workspace_name.strip(), domain=domain, status="active")
    db.add(tenant); db.flush()
    admin = User(tenant_id=tenant.id, full_name=data.full_name.strip(), email=email,
                 password_hash=hash_password(data.password), role=Role.ADMIN.value,
                 status="active", terms_accepted_at=now_utc())
    db.add(admin)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This company domain is already registered. Please ask your company admin for an invitation.")
    db.refresh(admin)
    # Admin accounts are active at registration; OTP is required at every login.
    return {"message": "Company and admin account created. Sign in to verify your email with OTP.", "email": admin.email}


@router.post("/verify-email", tags=["01. Registration"], deprecated=True)
def verify_email(data: VerifyOTPRequest, db: DBSession = Depends(get_db)):
    raise HTTPException(410, "Registration no longer requires OTP. Admin OTP is sent during sign-in.")


@router.post("/login", tags=["02. Login"])
def login(data: LoginRequest, request: Request, response: Response, db: DBSession = Depends(get_db)):
    email = str(data.email).lower().strip()
    check_auth_rate_limit(db, request, email=email)
    set_rls_context(db, auth_lookup=True)
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.password_hash or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    if user.status != "active": raise HTTPException(401, "Account is unavailable")
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id, Tenant.status == "active").first()
    if not tenant: raise HTTPException(401, "Account is unavailable")
    if user.role == "Admin":
        create_otp_challenge(db, user, "admin_login")
        return {"message": "OTP sent. Verify it to complete admin sign-in.", "requires_otp": True, "email": user.email}
    token = create_session(db, user)
    set_session_cookie(response, token)
    return {"message": "Login successful", "access_token": token, "token_type": "bearer", "user": user_data(user)}


@router.post("/request-otp", tags=["03. Passwordless OTP"])
def request_login_otp(data: RequestOTPRequest, request: Request, db: DBSession = Depends(get_db)):
    email = str(data.email).lower().strip()
    check_auth_rate_limit(db, request, email=email)
    set_rls_context(db, auth_lookup=True)
    user = db.query(User).filter(User.email == email).first()
    if user and user.status == "active":
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id, Tenant.status == "active").first()
        if tenant: create_otp_challenge(db, user, "admin_login" if user.role == "Admin" else "login")
    return {"message": "If the account is active, an OTP has been sent"}


@router.post("/verify-otp", tags=["03. Passwordless OTP"])
def verify_login_otp(data: VerifyOTPRequest, response: Response, db: DBSession = Depends(get_db)):
    set_rls_context(db, auth_lookup=True)
    email = str(data.email).lower().strip(); user = db.query(User).filter(User.email == email).first()
    if not user or user.status != "active": raise HTTPException(401, "Invalid OTP request")
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id, Tenant.status == "active").first()
    if not tenant: raise HTTPException(401, "Account is unavailable")
    latest_challenge = (
        db.query(AuthChallenge)
        .filter(
            AuthChallenge.user_id == user.id,
            AuthChallenge.purpose.in_(("google_login", "admin_login", "login")),
            AuthChallenge.revoked_at.is_(None),
        )
        .order_by(AuthChallenge.created_at.desc())
        .first()
    )
    if latest_challenge and latest_challenge.purpose == "google_login":
        purpose = "google_login"
    else:
        purpose = "admin_login" if user.role == "Admin" else "login"
    verify_otp_challenge(db, user, data.otp, purpose)
    if user.email_verified_at is None:
        user.email_verified_at = now_utc()
        db.commit()
    token = create_session(db, user)
    set_session_cookie(response, token)
    return {"message": "Login successful", "access_token": token, "token_type": "bearer", "user": user_data(user)}


@router.post("/logout", tags=["04. Session Management"])
def logout(response: Response, auth=Depends(get_auth_context), db: DBSession = Depends(get_db)):
    _, login_session = auth; login_session.revoked_at = now_utc(); db.commit()
    clear_session_cookie(response)
    return {"message": "Logged out successfully"}


@router.get("/me", tags=["04. Session Management"])
def get_current_user_profile(auth=Depends(get_auth_context), db: DBSession = Depends(get_db)):
    user, _ = auth
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    return {
        **user_data(user),
        "tenant_id": str(user.tenant_id),
        "company_name": tenant.workspace_name if tenant else "",
        "company_domain": tenant.domain if tenant else "",
    }


@router.post("/change-password", tags=["05. Password Management"])
def change_password(data: ChangePasswordRequest, response: Response, auth=Depends(get_auth_context), db: DBSession = Depends(get_db)):
    user, _ = auth; check_password(data.new_password, user.email)
    user.password_hash = hash_password(data.new_password)
    db.query(DBSessionModel).filter(DBSessionModel.user_id == user.id, DBSessionModel.revoked_at.is_(None)).update({"revoked_at": now_utc()}, synchronize_session=False)
    db.commit()
    clear_session_cookie(response)
    return {"message": "Password changed. Please log in again"}


@router.post("/forgot-password", tags=["05. Password Management"])
def forgot_password(data: ForgotPasswordRequest, request: Request, db: DBSession = Depends(get_db)):
    email = str(data.email).lower().strip()
    check_auth_rate_limit(db, request, email=email)
    set_rls_context(db, auth_lookup=True)
    user = db.query(User).filter(User.email == email).first()
    if user and user.status == "active":
        raw = generate_token(); challenge = AuthChallenge(user_id=user.id, purpose="password_reset", token_hash=hash_token(raw), expires_at=now_utc()+timedelta(minutes=RESET_TOKEN_MINUTES), attempts=0)
        db.add(challenge); db.commit()
        link = f"{FRONTEND_URL.rstrip('/')}/reset-password?{urlencode({'token': raw})}"
        try: send_password_reset_email(user.email, link)
        except Exception as exc: raise HTTPException(502, "Could not send password reset email") from exc
    return {"message": "If the account exists, a password reset link has been sent"}


@router.post("/reset-password", tags=["05. Password Management"])
def reset_password(data: ResetPasswordRequest, response: Response, db: DBSession = Depends(get_db)):
    set_rls_context(db, auth_lookup=True, password_reset=True)
    check_password(data.new_password)
    challenge = db.query(AuthChallenge).filter(AuthChallenge.token_hash == hash_token(data.token), AuthChallenge.purpose == "password_reset", AuthChallenge.consumed_at.is_(None), AuthChallenge.revoked_at.is_(None)).first()
    if not challenge: raise HTTPException(410, "Invalid or already used reset link")
    expiry = challenge.expires_at if challenge.expires_at.tzinfo else challenge.expires_at.replace(tzinfo=timezone.utc)
    if now_utc() >= expiry:
        challenge.consumed_at = now_utc(); db.commit(); raise HTTPException(410, "Reset link has expired")
    user = db.query(User).filter(User.id == challenge.user_id, User.status == "active").first()
    if not user: raise HTTPException(401, "Account is unavailable")
    check_password(data.new_password, user.email)
    user.password_hash = hash_password(data.new_password); challenge.consumed_at = now_utc()
    db.query(AuthChallenge).filter(AuthChallenge.user_id == user.id, AuthChallenge.purpose == "password_reset", AuthChallenge.id != challenge.id, AuthChallenge.consumed_at.is_(None)).update({"revoked_at": now_utc()}, synchronize_session=False)
    db.query(DBSessionModel).filter(DBSessionModel.user_id == user.id, DBSessionModel.revoked_at.is_(None)).update({"revoked_at": now_utc()}, synchronize_session=False)
    db.commit()
    clear_session_cookie(response)
    return {"message": "Password reset successfully. Please log in again"}
