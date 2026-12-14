
from datetime import timezone, timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DBSession

from app.db.database import get_db

from app.models.model import (
    Tenant,
    User,
    Session as DBSessionModel,
    AuthChallenge,
)

from app.schemas.schema import (
    RegisterRequest,
    LoginRequest,
    RequestOTPRequest,
    VerifyOTPRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    Role,
)

from app.core.security import (
    hash_password,
    verify_password,
    generate_token,
    hash_token,
)

from app.core.config import FRONTEND_URL
from app.core.constants import (
    PERSONAL_DOMAINS,
    RESET_TOKEN_MINUTES,
)

from app.services.auth_service import (
    now_utc,
    user_data,
    create_session,
)

from app.services.otp_service import (
    create_otp_challenge,
    verify_otp_challenge,
)

from app.services.password_service import check_password

from app.integrations.email_service import send_password_reset_email
from app.dependencies.authentication import get_auth_context
from app.dependencies.authentication import get_auth_context
router = APIRouter(
    prefix="/api/v1/auth",
)

# --------------------------------------------------
# 1. Admin registration
# --------------------------------------------------

@router.post("/register", status_code=201, tags=["01. Registration"])
def register(
    data: RegisterRequest,
    db: DBSession = Depends(get_db),
):
    email = str(data.email).lower().strip()
    domain = email.split("@")[-1]

    if domain in PERSONAL_DOMAINS:
        raise HTTPException(400, "Please use your company email")

    if db.query(Tenant).filter(Tenant.domain == domain).first():
        raise HTTPException(409, "A workspace already exists for this domain")

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Email is already registered")

    check_password(data.password)

    tenant = Tenant(
        workspace_name=data.workspace_name.strip(),
        domain=domain,
        status="pending_verify",
    )

    db.add(tenant)
    db.flush()

    admin = User(
        tenant_id=tenant.id,
        full_name=data.full_name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        role=Role.ADMIN.value,
        status="pending_verify",
        terms_accepted_at=now_utc(),
    )

    db.add(admin)
    db.commit()
    db.refresh(admin)

    create_otp_challenge(db, admin, "signup")

    return {
        "message": "Verification OTP sent to your email",
        "email": admin.email,
    }


# --------------------------------------------------
# 2. Verify Admin registration OTP
# --------------------------------------------------

@router.post("/verify-email", tags=["02. Email Verification"])
def verify_email(
    data: VerifyOTPRequest,
    db: DBSession = Depends(get_db),
):
    email = str(data.email).lower().strip()

    user = db.query(User).filter(User.email == email).first()

    if not user or user.role != Role.ADMIN.value:
        raise HTTPException(400, "Invalid verification request")

    if user.status != "pending_verify":
        raise HTTPException(400, "Account is not awaiting verification")

    verify_otp_challenge(db, user, data.otp, "signup")

    user.status = "active"
    user.email_verified_at = now_utc()

    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    tenant.status = "active"

    db.commit()

    token = create_session(db, user)

    return {
        "message": "Email verified and workspace activated",
        "access_token": token,
        "token_type": "bearer",
        "user": user_data(user),
    }

# --------------------------------------------------
# 3. Password login
# --------------------------------------------------

@router.post("/login", tags=["03. Login"])
def login(
    data: LoginRequest,
    db: DBSession = Depends(get_db),
):
    email = str(data.email).lower().strip()

    user = db.query(User).filter(User.email == email).first()

    if not user or not user.password_hash:
        raise HTTPException(401, "Invalid email or password")

    if not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")

    if user.status != "active":
        raise HTTPException(403, "Your account is not active")

    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()

    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Workspace is unavailable")

    token = create_session(db, user)

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user": user_data(user),
    }


# --------------------------------------------------
# 4. Passwordless login - request OTP
# --------------------------------------------------

@router.post("/request-otp", tags=["04. OTP Login"])
def request_login_otp(
    data: RequestOTPRequest,
    db: DBSession = Depends(get_db),
):
    email = str(data.email).lower().strip()

    user = db.query(User).filter(User.email == email).first()

    # Use a generic response to avoid exposing registered emails.
    if user and user.status == "active":
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()

        if tenant and tenant.status == "active":
            create_otp_challenge(db, user, "login")

    return {"message": "If the account is active, an OTP has been sent"}


# --------------------------------------------------
# 5. Passwordless login - verify OTP
# --------------------------------------------------

@router.post("/verify-otp", tags=["04. OTP Login"])
def verify_login_otp(
    data: VerifyOTPRequest,
    db: DBSession = Depends(get_db),
):
    email = str(data.email).lower().strip()

    user = db.query(User).filter(User.email == email).first()

    if not user or user.status != "active":
        raise HTTPException(401, "Invalid OTP request")

    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()

    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Workspace is unavailable")

    verify_otp_challenge(db, user, data.otp, "login")

    token = create_session(db, user)

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user": user_data(user),
    }

# --------------------------------------------------
# 6. Logout
# --------------------------------------------------

@router.post("/logout", tags=["05. Session Management"])
def logout(
    auth=Depends(get_auth_context),
    db: DBSession = Depends(get_db),
):
    user, login_session = auth

    login_session.revoked_at = now_utc()
    db.commit()

    return {"message": "Logged out successfully"}


# --------------------------------------------------
# 7. Change password
# --------------------------------------------------

@router.post("/change-password", tags=["06. Password Management"])
def change_password(
    data: ChangePasswordRequest,
    auth=Depends(get_auth_context),
    db: DBSession = Depends(get_db),
):
    user, login_session = auth

    check_password(data.new_password)
    user.password_hash = hash_password(data.new_password)

    # Revoke all existing sessions after password change.
    sessions = (
        db.query(DBSessionModel)
        .filter(
            DBSessionModel.user_id == user.id,
            DBSessionModel.revoked_at.is_(None),
        )
        .all()
    )

    for session in sessions:
        session.revoked_at = now_utc()

    db.commit()

    return {"message": "Password changed. Please log in again"}

# --------------------------------------------------
# 8. Forgot password - request magic link
# --------------------------------------------------

@router.post("/forgot-password", tags=["06. Password Management"])
def forgot_password(
    data: ForgotPasswordRequest,
    db: DBSession = Depends(get_db),
):
    email = str(data.email).lower().strip()
    user = db.query(User).filter(User.email == email).first()

    if user and user.status == "active":
        raw_token = generate_token()

        challenge = AuthChallenge(
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_token(raw_token),
            expires_at=now_utc() + timedelta(minutes=RESET_TOKEN_MINUTES),
            attempts=0,
        )

        db.add(challenge)
        db.commit()

        reset_link = (
            f"{FRONTEND_URL}/reset-password?"
            f"{urlencode({'token': raw_token})}"
        )

        try:
            send_password_reset_email(user.email, reset_link)
        except Exception:
            raise HTTPException(502, "Could not send password reset email")

    return {
        "message": "If the account exists, a password reset link has been sent"
    }


# --------------------------------------------------
# 9. Reset password using magic link
# --------------------------------------------------

@router.post("/reset-password", tags=["06. Password Management"])
def reset_password(
    data: ResetPasswordRequest,
    db: DBSession = Depends(get_db),
):
    check_password(data.new_password)

    challenge = (
        db.query(AuthChallenge)
        .filter(
            AuthChallenge.token_hash == hash_token(data.token),
            AuthChallenge.purpose == "password_reset",
            AuthChallenge.consumed_at.is_(None),
        )
        .first()
    )

    if not challenge:
        raise HTTPException(400, "Invalid or already used reset link")

    expiry = challenge.expires_at

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if now_utc() >= expiry:
        challenge.consumed_at = now_utc()
        db.commit()
        raise HTTPException(400, "Reset link has expired")

    user = db.query(User).filter(User.id == challenge.user_id).first()

    if not user or user.status != "active":
        raise HTTPException(403, "Account is unavailable")

    user.password_hash = hash_password(data.new_password)
    challenge.consumed_at = now_utc()

    # Revoke every existing session.
    sessions = (
        db.query(DBSessionModel)
        .filter(
            DBSessionModel.user_id == user.id,
            DBSessionModel.revoked_at.is_(None),
        )
        .all()
    )

    for session in sessions:
        session.revoked_at = now_utc()

    db.commit()

    return {"message": "Password reset successfully. Please log in again"}
