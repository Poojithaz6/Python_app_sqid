'''from fastapi import FastAPI
app=FastAPI()

@app.post(/workspaces)
def accept_details(email,password,terms_accepted,name):
    return {
        'full_name': name
        'email' : email
        'password_hash':password
        'terms_accepteed_at':terms_accepted

    }'''

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session as DBSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.database import get_db
from app.model import Tenant, User, Session as DBSessionModel, AuthChallenge
from app.schema import (
    RegisterRequest,
    LoginRequest,
    ChangePasswordRequest,
    CreateUserRequest,
    Role
)
from app.security import (
    hash_password,
    verify_password,
    generate_session_token,
    hash_session_token,
    generate_otp,
    hash_otp
)
from app.email_service import send_otp_email

app = FastAPI(title="Snip API")

bearer = HTTPBearer()

SESSION_MINUTES = 30
INVITATION_HOURS = 48

PERSONAL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "protonmail.com"
}


# -------------------------
# Helper functions
# -------------------------

def now_utc():
    return datetime.now(timezone.utc)


def validate_password(password: str):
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


def create_session(db: DBSession, user: User):
    token = generate_session_token()
    current_time = now_utc()

    new_session = DBSessionModel(
        user_id=user.id,
        session_token_hash=hash_session_token(token),
        last_activity_at=current_time,
        expires_at=current_time + timedelta(minutes=SESSION_MINUTES)
    )

    db.add(new_session)
    db.commit()

    return token


def get_auth_context(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: DBSession = Depends(get_db)
):
    token = credentials.credentials
    token_hash = hash_session_token(token)

    login_session = (
        db.query(DBSessionModel)
        .filter(DBSessionModel.session_token_hash == token_hash)
        .first()
    )

    if not login_session or login_session.revoked_at is not None:
        raise HTTPException(401, "Invalid or revoked session")

    current_time = now_utc()

    if (
        current_time >= login_session.expires_at
        or current_time - login_session.last_activity_at
        >= timedelta(minutes=SESSION_MINUTES)
    ):
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(401, "Session expired. Please log in again.")

    user = db.query(User).filter(User.id == login_session.user_id).first()

    if not user or user.status == "disabled":
        login_session.revoked_at = current_time
        db.commit()
        raise HTTPException(401, "User account is unavailable")

    # Refresh the 30-minute inactivity window.
    login_session.last_activity_at = current_time
    login_session.expires_at = current_time + timedelta(minutes=SESSION_MINUTES)
    db.commit()

    return user, login_session


def require_full_access(auth=Depends(get_auth_context)):
    user, login_session = auth

    if user.must_change_password:
        raise HTTPException(
            403,
            "Change your temporary password before accessing this resource"
        )

    if user.status != "active":
        raise HTTPException(403, "Your account is not active")

    return user, login_session


def user_data(user: User):
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "status": user.status
    }


# -------------------------
# 1. Register workspace
# -------------------------

@app.post("/api/v1/auth/register", status_code=201)
def register_workspace(
    data: RegisterRequest,
    db: DBSession = Depends(get_db)
):
    email = str(data.email).lower().strip()
    domain = email.split("@")[-1]


    if domain in PERSONAL_DOMAINS:
        raise HTTPException(
            400,
            "Please use your company email address"
        )

    if db.query(Tenant).filter(Tenant.domain == domain).first():
        raise HTTPException(
            409,
            "A workspace already exists for this email domain"
        )

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "This email is already registered")

    validate_password(data.password)

    try:
        tenant = Tenant(
            workspace_name=data.workspace_name.strip(),
            domain=domain,
            status="pending_verification"
        )

        db.add(tenant)
        db.flush()

        admin = User(
            tenant_id=tenant.id,
            full_name=data.full_name.strip(),
            email=email,
            password_hash=hash_password(data.password),
            role=Role.ADMIN.value,
            status="pending_verification",
            must_change_password=False,
            terms_accepted_at=now_utc()
        )

        db.add(admin)
        db.flush()

        otp=generate_otp()

        challenge = AuthChallenge(
            user_id=admin.id,
            purpose="email_verification",
            token_hash=hash_otp(otp),
            expires_at=now_utc() + timedelta(minutes=10),
            attempts=0
        )

        db.add(challenge)
        db.commit()

        db.refresh(tenant)
        db.refresh(admin)
        send_otp_email(admin.email,otp)


        return {
            "message": "Workspace created successfully",
            "tenant_id": str(tenant.id),
            "user": user_data(admin)
        }

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409,
            "This workspace domain or email is already registered"
        )

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Could not create workspace")


# -------------------------
# 2. Login
# -------------------------

@app.post("/api/v1/auth/login")
def login(
    data: LoginRequest,
    db: DBSession = Depends(get_db)
):
    email = str(data.email).lower().strip()

    user = db.query(User).filter(User.email == email).first()

    if not user:
        raise HTTPException(401, "Invalid email or password")

    if user.status == "disabled":
        raise HTTPException(403, "Your account is disabled")

    # Invited users sign in using their temporary password.
    if user.must_change_password:
        if (
            not user.temp_password_hash
            or not user.temp_password_expires_at
        ):
            raise HTTPException(401, "Invalid email or password")

        if now_utc() >= user.temp_password_expires_at:
            user.status = "disabled"
            user.temp_password_hash = None
            db.commit()
            raise HTTPException(
                403,
                "Temporary password expired. Ask your Admin to reissue it."
            )

        valid = verify_password(
            data.password,
            user.temp_password_hash
        )

    else:
        valid = (
            user.password_hash is not None
            and verify_password(data.password, user.password_hash)
        )

    if not valid:
        raise HTTPException(401, "Invalid email or password")

    token = create_session(db, user)

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "must_change_password": user.must_change_password
    }


# -------------------------
# 3. Logout
# -------------------------

@app.post("/api/v1/auth/logout")
def logout(auth=Depends(get_auth_context), db: DBSession = Depends(get_db)):
    user, login_session = auth

    login_session.revoked_at = now_utc()
    db.commit()

    return {"message": "Logged out successfully"}


# -------------------------
# 4. Change password
# -------------------------

@app.post("/api/v1/auth/change-password")
def change_password(
    data: ChangePasswordRequest,
    auth=Depends(get_auth_context),
    db: DBSession = Depends(get_db)
):
    user, login_session = auth

    validate_password(data.new_password)

    user.password_hash = hash_password(data.new_password)
    user.temp_password_hash = None
    user.temp_password_expires_at = None
    user.must_change_password = False
    user.status = "active"

    db.commit()

    return {"message": "Password changed successfully"}


# -------------------------
# 5. Admin / Coordinator adds user
# -------------------------

@app.post("/api/v1/users", status_code=201)
def create_user(
    data: CreateUserRequest,
    auth=Depends(require_full_access),
    db: DBSession = Depends(get_db)
):
    current_user, login_session = auth

    requested_role = data.role.value

    if current_user.role == Role.ADMIN.value:
        allowed_roles = {
            Role.COORDINATOR.value,
            Role.MEMBER.value,
            Role.VIEWER.value
        }

    elif current_user.role == Role.COORDINATOR.value:
        allowed_roles = {
            Role.MEMBER.value,
            Role.VIEWER.value
        }

    else:
        raise HTTPException(403, "You cannot add users")

    if requested_role not in allowed_roles:
        raise HTTPException(403, "You cannot assign this role")

    email = str(data.email).lower().strip()
    domain = email.split("@")[-1]

    tenant = db.query(Tenant).filter(
        Tenant.id == current_user.tenant_id
    ).first()

    if domain != tenant.domain:
        raise HTTPException(
            400,
            "User email must belong to your workspace domain"
        )

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "This email is already registered")

    temporary_password = secrets.token_urlsafe(12)

    new_user = User(
        tenant_id=current_user.tenant_id,
        full_name=data.full_name.strip(),
        email=email,
        temp_password_hash=hash_password(temporary_password),
        temp_password_expires_at=(
            now_utc() + timedelta(hours=INVITATION_HOURS)
        ),
        must_change_password=True,
        role=requested_role,
        status="pending_confirmation"
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This email is already registered")

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(500, "Could not create user")

    try:
        send_temp_password_email(
            email,
            data.full_name,
            temporary_password
        )
    except Exception:
        # The user remains pending. Admin can reissue the password.
        raise HTTPException(
            502,
            "User was created, but invitation email failed. Please reissue the password."
        )

    return {
        "message": "User created and invitation email sent",
        "user": user_data(new_user),
        "temporary_password_expires_at": (
            new_user.temp_password_expires_at.isoformat()
        )
    }
# -------------------------
# 6. Reissue temporary password
# -------------------------

@app.post("/api/v1/users/{user_id}/reissue-password")
def reissue_password(
    user_id: str,
    auth=Depends(require_full_access),
    db: DBSession = Depends(get_db)
):
    current_user, login_session = auth

    if current_user.role != Role.ADMIN.value:
        raise HTTPException(403, "Only Admin can reissue passwords")

    try:
        target_user = (
            db.query(User)
            .filter(
                User.id == user_id,
                User.tenant_id == current_user.tenant_id
            )
            .first()
        )
    except (ValueError, SQLAlchemyError):
        raise HTTPException(400, "Invalid user ID")

    if not target_user:
        raise HTTPException(404, "User not found")

    if target_user.status not in {"pending_confirmation", "disabled"}:
        raise HTTPException(
            400,
            "A temporary password can only be reissued to an invited user"
        )

    temporary_password = secrets.token_urlsafe(12)

    target_user.temp_password_hash = hash_password(temporary_password)
    target_user.temp_password_expires_at = (
        now_utc() + timedelta(hours=INVITATION_HOURS)
    )
    target_user.must_change_password = True
    target_user.status = "pending_confirmation"

    db.commit()

    try:
        send_temp_password_email(
            target_user.email,
            target_user.full_name,
            temporary_password
        )
    except Exception:
        raise HTTPException(
            502,
            "Password was reissued, but email delivery failed"
        )

    return {
        "message": "New temporary password sent",
        "expires_at": target_user.temp_password_expires_at.isoformat()
    }
