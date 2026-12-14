
from datetime import timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session as DBSession

from app.models.model import User, AuthChallenge

from app.core.constants import (
    OTP_MINUTES,
    MAX_OTP_ATTEMPTS,
)

from app.core.security import (
    generate_otp,
    hash_otp,
    verify_otp,
)

from app.integrations.email_service import send_otp_email
from app.services.auth_service import now_utc


def create_otp_challenge(
    db: DBSession,
    user: User,
    purpose: str,
):
    """Create a new OTP challenge and send the OTP to the user's email."""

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
    """Verify the OTP, expiry, and maximum allowed attempts."""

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
