import ipaddress
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import TRUST_PROXY_HEADERS
from app.core.constants import (
    AUTH_EMAIL_RATE_LIMIT,
    AUTH_IP_RATE_LIMIT,
    AUTH_RATE_WINDOW_MINUTES,
    RATE_LIMIT_CLEANUP_MINUTES,
    REDIRECT_CODE_RATE_LIMIT,
    REDIRECT_IP_RATE_LIMIT,
)


logger = logging.getLogger(__name__)


def extract_client_ip(request: Request) -> str:
    """
    Extract client IP (FR-RL2).

    X-Forwarded-For is trusted only when TRUST_PROXY_HEADERS is enabled;
    otherwise the direct socket client IP is used. IPv6 addresses are
    normalized to their /64 network prefix.
    """
    raw_ip = None

    if TRUST_PROXY_HEADERS:
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            raw_ip = forwarded_for.split(",")[0].strip()

    if not raw_ip and request.client:
        raw_ip = request.client.host

    if not raw_ip:
        return "unknown"

    try:
        addr = ipaddress.ip_address(raw_ip)
        if isinstance(addr, ipaddress.IPv6Address):
            network = ipaddress.ip_network(f"{addr}/64", strict=False)
            return str(network)
        return str(addr)
    except ValueError:
        return raw_ip


def _fixed_window_start(now: datetime, window_minutes: int) -> datetime:
    """Compute the aligned fixed window start timestamp in UTC."""
    floored_minute = (now.minute // window_minutes) * window_minutes
    return now.replace(minute=floored_minute, second=0, microsecond=0)


def increment_rate_limit(
    db: Session,
    key: str,
    window_start: datetime,
    timeout_ms: int = 100,
) -> int:
    """
    Atomically increment a counter row in rate_limits and return hits (FR-RL1).
    """
    is_postgres = bool(db.bind and db.bind.dialect.name == "postgresql")

    if is_postgres:
        db.execute(
            text("SET LOCAL statement_timeout = :timeout_ms"),
            {"timeout_ms": int(timeout_ms)},
        )

    hits = db.execute(
        text(
            """
            INSERT INTO rate_limits (key, window_start, hits)
            VALUES (:key, :window_start, 1)
            ON CONFLICT (key, window_start)
            DO UPDATE SET hits = rate_limits.hits + 1
            RETURNING hits
            """
        ),
        {"key": key, "window_start": window_start},
    ).scalar_one()

    db.commit()
    return int(hits)


def cleanup_expired_rate_limits(
    db: Session,
    older_than_minutes: int = RATE_LIMIT_CLEANUP_MINUTES,
) -> int:
    """Delete expired rate_limits windows older than older_than_minutes (FR-RL4)."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=older_than_minutes)
    result = db.execute(
        text("DELETE FROM rate_limits WHERE window_start < :cutoff"),
        {"cutoff": cutoff},
    )
    db.commit()
    return int(result.rowcount or 0)


def check_redirect_rate_limit(
    db: Session,
    request: Request,
    short_code: str,
) -> dict[str, str]:
    """
    Enforce per-IP (300/min) and per-code (5000/min) redirect limits.

    Fails OPEN if the rate_limits query errors or times out (FR-RL4).
    """
    now = datetime.now(timezone.utc)
    window_start = _fixed_window_start(now, 1)
    retry_after = max(1, int((window_start + timedelta(minutes=1) - now).total_seconds()))
    client_ip = extract_client_ip(request)

    try:
        ip_hits = increment_rate_limit(db, f"ip:{client_ip}", window_start)
        code_hits = increment_rate_limit(db, f"code:{short_code}", window_start)
    except Exception:
        db.rollback()
        logger.exception("Redirect rate limiter failed; failing open")
        return {}

    remaining = max(0, REDIRECT_IP_RATE_LIMIT - ip_hits)
    headers = {
        "RateLimit-Limit": str(REDIRECT_IP_RATE_LIMIT),
        "RateLimit-Remaining": str(remaining),
    }

    if ip_hits > REDIRECT_IP_RATE_LIMIT or code_hits > REDIRECT_CODE_RATE_LIMIT:
        headers["Retry-After"] = str(retry_after)
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers=headers,
        )

    return headers


def check_auth_rate_limit(
    db: Session,
    request: Request,
    email: str | None = None,
) -> None:
    """
    Enforce auth rate limits: 5/15min per IP and 20/15min per email.

    Fails CLOSED if the limiter query errors or times out (FR-RL4).
    """
    now = datetime.now(timezone.utc)
    window_start = _fixed_window_start(now, AUTH_RATE_WINDOW_MINUTES)
    retry_after = max(
        1,
        int((window_start + timedelta(minutes=AUTH_RATE_WINDOW_MINUTES) - now).total_seconds()),
    )
    client_ip = extract_client_ip(request)

    try:
        ip_hits = increment_rate_limit(db, f"ip:{client_ip}", window_start)
        email_hits = 0
        if email:
            email_hits = increment_rate_limit(
                db,
                f"email:{email.lower().strip()}",
                window_start,
            )
    except Exception as exc:
        db.rollback()
        logger.exception("Auth rate limiter failed; failing closed")
        raise HTTPException(
            status_code=503,
            detail="Authentication temporarily unavailable. Please try again shortly.",
        ) from exc

    if ip_hits > AUTH_IP_RATE_LIMIT or email_hits > AUTH_EMAIL_RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Too many authentication attempts. Please try again later.",
            headers={
                "RateLimit-Limit": str(AUTH_IP_RATE_LIMIT),
                "RateLimit-Remaining": "0",
                "Retry-After": str(retry_after),
            },
        )
