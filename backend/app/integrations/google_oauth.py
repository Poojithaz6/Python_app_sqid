import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GOOGLE_REDIRECT_URI,
    FERNET_KEY,
)
from app.models.model import OAuthTransaction, User
from app.core.security import hash_token


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"

def get_fernet():
    if not FERNET_KEY:
        raise RuntimeError("FERNET_KEY is missing in .env")
    return Fernet(FERNET_KEY.encode())


def encrypt_verifier(verifier: str) -> str:
    return get_fernet().encrypt(verifier.encode()).decode()


def decrypt_verifier(encrypted_verifier: str) -> str:
    return get_fernet().decrypt(encrypted_verifier.encode()).decode()

def create_pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    import base64

    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def create_google_login_url(db: Session) -> str:
    if not all([
        GOOGLE_CLIENT_ID,
        GOOGLE_CLIENT_SECRET,
        GOOGLE_REDIRECT_URI,
        FERNET_KEY,
    ]):
        raise RuntimeError("Google OAuth configuration is missing.")

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = create_pkce_challenge(verifier)

    transaction = OAuthTransaction(
        state_hash=hash_token(state),
        nonce_hash=hash_token(nonce),
        code_verifier_encrypted=encrypt_verifier(verifier),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )

    db.add(transaction)
    db.commit()

    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }

    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def verify_google_callback(
    code: str,
    state: str,
    db: Session,
) -> dict:
    transaction = (
        db.query(OAuthTransaction)
        .filter(OAuthTransaction.state_hash == hash_token(state))
        .first()
    )

    if not transaction:
        raise HTTPException(400, "Invalid OAuth state.")

    now = datetime.now(timezone.utc)
    expires_at = transaction.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at < now or transaction.consumed_at is not None:
        raise HTTPException(400, "OAuth session expired or already used.")

    verifier = decrypt_verifier(transaction.code_verifier_encrypted)
    expected_nonce_hash = transaction.nonce_hash

    # Mark the transaction as used to prevent callback replay.
    transaction.consumed_at = now
    db.commit()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "redirect_uri": GOOGLE_REDIRECT_URI,
                    "grant_type": "authorization_code",
                    "code_verifier": verifier,
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Unable to reach Google authentication service.") from exc

    if response.status_code != 200:
        raise HTTPException(401, "Google token exchange failed.")

    tokens = response.json()
    id_token = tokens.get("id_token")

    if not id_token:
        raise HTTPException(401, "Google did not return an ID token.")

    try:
        jwks_client = jwt.PyJWKClient(GOOGLE_JWKS_URL)
        signing_key = jwks_client.get_signing_key_from_jwt(id_token)

        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=GOOGLE_CLIENT_ID,
            issuer=[
                "https://accounts.google.com",
                "accounts.google.com",
            ],
            options={
                "require": ["exp", "iat", "iss", "aud", "sub"],
            },
        )

    except jwt.InvalidTokenError:
        raise HTTPException(401, "Google ID token is invalid.")
    except Exception:
        raise HTTPException(401, "Could not verify Google's ID token.")

    if hash_token(claims.get("nonce", "")) != expected_nonce_hash:
        raise HTTPException(401, "Invalid OIDC nonce.")

    if claims.get("email_verified") is not True:
        raise HTTPException(401, "Google email is not verified.")

    return {
        "google_subject": claims["sub"],
        "email": claims["email"].lower(),
        "email_verified": True,
    }


def find_existing_google_user(db: Session, google_email: str):
    user = (
        db.query(User)
        .filter(User.email == google_email.lower())
        .first()
    )

    if not user:
        raise HTTPException(403, "No existing Snip account found.")

    if user.status != "active":
        raise HTTPException(403, "Your Snip account is not active.")

    if not user.tenant or user.tenant.status != "active":
        raise HTTPException(403, "Your workspace is not active.")

    return user
