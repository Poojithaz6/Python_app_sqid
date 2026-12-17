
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

    current_time = now_utc()

    old_challenges = (
        db.query(AuthChallenge)
        .filter(
            AuthChallenge.user_id == user.id,
            AuthChallenge.purpose == purpose,
            AuthChallenge.revoked_at.is_(None),
        )
        .all()
    )

    for old in old_challenges:
        if old.consumed_at is None:
            db.delete(old)
        else:
            old.revoked_at = current_time

    otp = generate_otp()

    challenge = AuthChallenge(
        user_id=user.id,
        purpose=purpose,
        token_hash=hash_otp(otp),
        expires_at=current_time + timedelta(minutes=OTP_MINUTES),
        created_at=current_time,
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
    """Verify the OTP, expiry, and maximum allowed attempts (AC2)."""

    challenge = (
        db.query(AuthChallenge)
        .filter(
            AuthChallenge.user_id == user.id,
            AuthChallenge.purpose == purpose,
            AuthChallenge.revoked_at.is_(None),
        )
        .order_by(AuthChallenge.created_at.desc())
        .first()
    )

    if not challenge:
        raise HTTPException(400, "No active OTP found")

    if challenge.consumed_at is not None:
        if challenge.attempts >= MAX_OTP_ATTEMPTS:
            raise HTTPException(
                429,
                "Too many incorrect attempts. Please request a new OTP.",
            )
        raise HTTPException(400, "No active OTP found")

    expiry = challenge.expires_at

    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    current_time = now_utc()

    if current_time >= expiry:
        challenge.consumed_at = current_time
        db.commit()
        raise HTTPException(400, "OTP expired")

    if challenge.attempts >= MAX_OTP_ATTEMPTS:
        challenge.consumed_at = current_time
        db.commit()
        raise HTTPException(
            429,
            "Too many incorrect attempts. Please request a new OTP.",
        )

    if not verify_otp(otp, challenge.token_hash):
        challenge.attempts += 1

        if challenge.attempts >= MAX_OTP_ATTEMPTS:
            challenge.consumed_at = current_time

        db.commit()
        raise HTTPException(400, "Incorrect OTP")

    challenge.consumed_at = current_time
    db.commit()
