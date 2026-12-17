
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from fastapi import HTTPException, status

from app.core.config import JWT_SECRET_KEY, JWT_ALGORITHM


# --------------------------------------------------
# PASSWORD HASHING
# --------------------------------------------------

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hasher.verify(password, hashed_password)


# --------------------------------------------------
# SECURE RANDOM TOKENS
# --------------------------------------------------

def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --------------------------------------------------
# OTP
# --------------------------------------------------

def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp: str) -> str:
    # A keyed hash prevents a database-only attacker from cheaply enumerating
    # the one-million possible six-digit OTP values.
    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is required to hash OTPs")
    return hmac.new(JWT_SECRET_KEY.encode(), otp.encode(), hashlib.sha256).hexdigest()


def verify_otp(otp: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(otp), stored_hash)


# --------------------------------------------------
# JWT
# --------------------------------------------------

def create_access_token(
    user_id: str,
    tenant_id: str,
    expires_minutes: int = 15,
) -> str:

    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is missing from .env")

    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
        "jti": secrets.token_urlsafe(16),
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )


def verify_access_token(token: str) -> dict:

    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is missing from .env")

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )

        if not payload.get("sub") or not payload.get("tenant_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token",
            )

        return payload

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )


# --------------------------------------------------
# RBAC: USER CREATION PERMISSIONS
# --------------------------------------------------

ROLE_CREATION_PERMISSIONS = {
    "Admin": {"Coordinator", "Member", "Viewer"},
    "Coordinator": {"Member", "Viewer"},
    "Member": set(),
    "Viewer": set(),
}


def can_create_user(actor_role: str, target_role: str) -> bool:
    allowed_roles = ROLE_CREATION_PERMISSIONS.get(actor_role, set())
    return target_role in allowed_roles


def check_user_creation_permission(
    actor_role: str,
    target_role: str,
):
    if not can_create_user(actor_role, target_role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to create this user",
        )
