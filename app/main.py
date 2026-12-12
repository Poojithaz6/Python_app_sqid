
from datetime import datetime, timedelta, timezone
from uuid import UUID
from urllib.parse import urlencode

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Response,
    Query,
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session as DBSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.database import get_db
from app.model import (
    Tenant,
    User,
    Session as DBSessionModel,
    AuthChallenge,
    Invitation,
    OAuthIdentity,
)
from app.schema import (
    RegisterRequest,
    LoginRequest,
    RequestOTPRequest,
    VerifyOTPRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    CreateUserRequest,
    AcceptInvitationRequest,
    Role,
)
from app.security import (
    hash_password,
    verify_password,
    generate_token,
    hash_token,
    generate_otp,
    hash_otp,
    verify_otp,
    create_access_token,
    verify_access_token,
    check_user_creation_permission,
)
from app.email_service import (
    send_otp_email,
    send_invitation_email,
    send_password_reset_email,
)
from app.config import FRONTEND_URL
from app.oauth import (
    create_google_login_url,
    verify_google_callback,
)


openapi_tags = [
    {"name": "01. Registration", "description": "Create a Snip workspace and register its first Admin."},
    {"name": "02. Email Verification", "description": "Verify the Admin email address and activate the workspace."},
    {"name": "03. Login", "description": "Sign in using email and password."},
    {"name": "04. OTP Login", "description": "Request and verify a passwordless login OTP."},
    {"name": "05. Session Management", "description": "Log out and manage the current authenticated session."},
    {"name": "06. Password Management", "description": "Change a password or recover access using a reset link."},
    {"name": "07. User & Invitations", "description": "Create team users and accept invitations."},
    {"name": "08. Google Authentication", "description": "Sign in with Google using OpenID Connect."},
    {"name": "09. Health Check", "description": "Check whether the Snip API is running."},
]

app = FastAPI(title="Snip API", openapi_tags=openapi_tags)
bearer = HTTPBearer()

SESSION_MINUTES = 15
OTP_MINUTES = 10
MAX_OTP_ATTEMPTS = 5
INVITATION_HOURS = 48
RESET_TOKEN_MINUTES = 30

PERSONAL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "protonmail.com",
}


def now_utc():
    return datetime.now(timezone.utc)


def check_password(password: str):
    if len(password) < 12:
        raise HTTPException(400, "Password must contain at least 12 characters")

    if not any(c.isupper() for c in password):
        raise HTTPException(400, "Password needs an uppercase letter")

    if not any(c.islower() for c in password):
        raise HTTPException(400, "Password needs a lowercase letter")

    if not any(c.isdigit() for c in password):
        raise HTTPException(400, "Password needs a number")

    if not any(not c.isalnum() for c in password):
        raise HTTPException(400, "Password needs a special character")


def user_data(user: User):
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
    }


def create_session(db: DBSession, user: User):
    token = create_access_token(
        user_id=str(user.id),
        tenant_id=str(user.tenant_id),
        expires_minutes=SESSION_MINUTES,
    )

    current_time = now_utc()

    login_session = DBSessionModel(
        user_id=user.id,
        session_token_hash=hash_token(token),
        last_activity_at=current_time,
        expires_at=current_time + timedelta(minutes=SESSION_MINUTES),
    )

    db.add(login_session)
    db.commit()

    return token


def create_otp_challenge(
    db: DBSession,
    user: User,
    purpose: str,
):
    old_challenges = (
        db.query(AuthChallenge)
        .filter(
            AuthChallenge.user_id == user.id,
            AuthChallenge.purpose == purpose,
            AuthChallenge.consumed_at.is_(None),
        )
        .all()
    )

    for old in old_challenges:
        db.delete(old)

    otp = generate_otp()

    challenge = AuthChallenge(
        user_id=user.id,
        purpose=purpose,
        token_hash=hash_otp(otp),
        expires_at=now_utc() + timedelta(minutes=OTP_MINUTES),
        attempts=0,
    )

    db.add(challenge)
    db.commit()

    try:
        send_otp_email(user.email, otp, purpose)
    except Exception:
        db.delete(challenge)
        db.commit()
        raise HTTPException(502, "Could not send OTP email")

    return challenge


def verify_otp_challenge(
    db: DBSession,
    user: User,
    otp: str,
    purpose: str,
):
    challenge = (
        db.query(AuthChallenge)
        .filter(
            AuthChallenge.user_id == user.id,
            AuthChallenge.purpose == purpose,
            AuthChallenge.consumed_at.is_(None),
        )
        .order_by(AuthChallenge.created_at.desc())
        .first()
    )

    if not challenge:
        raise HTTPException(400, "No active OTP found")

    expiry = challenge.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if now_utc() >= expiry:
        challenge.consumed_at = now_utc()
        db.commit()
        raise HTTPException(400, "OTP expired")

    if challenge.attempts >= MAX_OTP_ATTEMPTS:
        challenge.consumed_at = now_utc()
        db.commit()
        raise HTTPException(429, "Too many incorrect attempts")

    if not verify_otp(otp, challenge.token_hash):
        challenge.attempts += 1

        if challenge.attempts >= MAX_OTP_ATTEMPTS:
            challenge.consumed_at = now_utc()

        db.commit()
        raise HTTPException(400, "Incorrect OTP")

    challenge.consumed_at = now_utc()
    db.commit()


def get_auth_context(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: DBSession = Depends(get_db),
):
    token = credentials.credentials

    try:
        payload = verify_access_token(token)
        user_id = UUID(payload["sub"])
        tenant_id = UUID(payload["tenant_id"])
    except Exception:
        raise HTTPException(401, "Invalid access token")

    login_session = (
        db.query(DBSessionModel)
        .filter(
            DBSessionModel.session_token_hash == hash_token(token),
            DBSessionModel.user_id == user_id,
        )
        .first()
    )

    current_time = now_utc()

    if not login_session or login_session.revoked_at is not None:
        raise HTTPException(401, "Invalid or revoked session")

    expiry = login_session.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if current_time >= expiry:
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(401, "Session expired. Please log in again")

    user = (
        db.query(User)
        .filter(
            User.id == user_id,
            User.tenant_id == tenant_id,
        )
        .first()
    )

    if not user or user.status != "active":
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(403, "User account is unavailable")

    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == user.tenant_id)
        .first()
    )

    if not tenant or tenant.status != "active":
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(403, "Workspace is unavailable")

    login_session.last_activity_at = current_time
    db.commit()

    return user, login_session


# --------------------------------------------------
# 1. Admin registration
# --------------------------------------------------

@app.post("/api/v1/auth/register", status_code=201, tags=["01. Registration"])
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

@app.post("/api/v1/auth/verify-email", tags=["02. Email Verification"])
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

@app.post("/api/v1/auth/login", tags=["03. Login"])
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

@app.post("/api/v1/auth/request-otp", tags=["04. OTP Login"])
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

@app.post("/api/v1/auth/verify-otp", tags=["04. OTP Login"])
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

@app.post("/api/v1/auth/logout", tags=["05. Session Management"])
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

@app.post("/api/v1/auth/change-password", tags=["06. Password Management"])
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
# 8. Admin / Coordinator creates an employee
# --------------------------------------------------

@app.post("/api/v1/users", status_code=201, tags=["07. User & Invitations"])
def create_user(
    data: CreateUserRequest,
    auth=Depends(get_auth_context),
    db: DBSession = Depends(get_db),
):
    current_user, login_session = auth

    check_user_creation_permission(current_user.role, data.role.value)

    email = str(data.email).lower().strip()
    domain = email.split("@")[-1]

    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == current_user.tenant_id)
        .first()
    )

    if not tenant or domain != tenant.domain:
        raise HTTPException(400, "Employee email must use your company domain")

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "Email is already registered")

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

    raw_token = generate_token()
    expiry = now_utc() + timedelta(hours=INVITATION_HOURS)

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
        "user": user_data(new_user),
        "expires_at": expiry.isoformat(),
    }


# --------------------------------------------------
# 9. Accept invitation and set password
# --------------------------------------------------

@app.post("/api/v1/auth/accept-invitation", tags=["07. User & Invitations"])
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


# --------------------------------------------------
# 10. Forgot password - request magic link
# --------------------------------------------------

@app.post("/api/v1/auth/forgot-password", tags=["06. Password Management"])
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
# 11. Reset password using magic link
# --------------------------------------------------

@app.post("/api/v1/auth/reset-password", tags=["06. Password Management"])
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


# --------------------------------------------------
# 12. Google OIDC - start login
# --------------------------------------------------

@app.get("/api/v1/auth/google", tags=["08. Google Authentication"])
def google_login(db: DBSession = Depends(get_db)):
    login_url = create_google_login_url(db)
    return {"authorization_url": login_url}


# --------------------------------------------------
# 13. Google OIDC - callback
# --------------------------------------------------

@app.get("/api/v1/auth/google/callback", tags=["08. Google Authentication"])
async def google_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: DBSession = Depends(get_db),
):
    google_data = await verify_google_callback(code, state, db)

    google_subject = google_data["google_subject"]
    google_email = google_data["email"]

    identity = (
        db.query(OAuthIdentity)
        .filter(
            OAuthIdentity.provider == "google",
            OAuthIdentity.subject == google_subject,
        )
        .first()
    )

    if identity:
        user = db.query(User).filter(User.id == identity.user_id).first()
    else:
        user = (
            db.query(User)
            .filter(User.email == google_email)
            .first()
        )

        if not user:
            raise HTTPException(403, "No existing Snip account found")

        if user.status != "active":
            raise HTTPException(403, "Your Snip account is not active")

        existing_identity = (
            db.query(OAuthIdentity)
            .filter(
                OAuthIdentity.user_id == user.id,
                OAuthIdentity.provider == "google",
            )
            .first()
        )

        if existing_identity:
            raise HTTPException(
                403,
                "This Snip account is already linked to another Google identity",
            )

        identity = OAuthIdentity(
            user_id=user.id,
            provider="google",
            issuer="https://accounts.google.com",
            subject=google_subject,
        )

        db.add(identity)
        db.commit()

    if not user or user.status != "active":
        raise HTTPException(403, "Your Snip account is not active")

    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()

    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Workspace is unavailable")

    token = create_session(db, user)

    return {
        "message": "Google login successful",
        "access_token": token,
        "token_type": "bearer",
        "user": user_data(user),
    }


# --------------------------------------------------
# 14. Health check
# --------------------------------------------------

@app.get("/health", tags=["09. Health Check"])
def health_check():
    return {"status": "ok"}
