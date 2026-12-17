import hashlib
import logging
import re
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import JWT_SECRET_KEY
from app.db.database import get_db
from app.models.model import Click, Link, Tenant
from app.services.rate_limit_service import (
    check_redirect_rate_limit,
    extract_client_ip,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    tags=["10. Public Redirects"],
)

SHORT_CODE_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,100}$")
PREVIEW_BOT_MARKERS = (
    "whatsapp",
    "facebookexternalhit",
    "facebot",
    "instagram",
    "slackbot",
    "twitterbot",
    "discordbot",
    "linkedinbot",
    "telegrambot",
)


def _is_preview_bot(user_agent: str | None) -> bool:
    if not user_agent:
        return False
    ua_lower = user_agent.lower()
    return any(marker in ua_lower for marker in PREVIEW_BOT_MARKERS)


def _hash_ip(raw_ip: str) -> str:
    salt = JWT_SECRET_KEY or "snip-ip-salt"
    return hashlib.sha256(f"{salt}:{raw_ip}".encode()).hexdigest()


def _lookup_public_link(db: Session, code: str) -> dict | None:
    """
    Look up a short code via the SECURITY DEFINER PostgreSQL function,
    falling back to a direct ORM query only when running on SQLite in tests.
    """
    if db.bind and db.bind.dialect.name == "sqlite":
        row = db.query(Link).filter(Link.short_code == code).first()
        if not row:
            return None
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "destination_url": row.destination_url,
            "deleted_at": row.deleted_at,
        }

    result = (
        db.execute(
            text(
                """
                SELECT id, tenant_id, destination_url, deleted_at
                FROM snip_public_link_lookup(:code)
                """
            ),
            {"code": code},
        )
        .mappings()
        .first()
    )
    return dict(result) if result else None


def _record_click_safely(
    db: Session,
    link_id,
    tenant_id,
    request: Request,
) -> None:
    """
    Record a click in PostgreSQL synchronously before returning 302 (FR-R5).
    Failures are logged and swallowed so a valid redirect never errors (FR-R6).
    """
    try:
        if db.bind and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('snip.tenant_id', :tid, true)"),
                {"tid": str(tenant_id)},
            )

        user_agent = request.headers.get("user-agent")
        referrer = request.headers.get("referer")
        client_ip = extract_client_ip(request)

        click = Click(
            tenant_id=tenant_id,
            link_id=link_id,
            referrer=referrer[:2000] if referrer else None,
            user_agent=user_agent[:500] if user_agent else None,
            ip_hash=_hash_ip(client_ip),
        )
        db.add(click)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Click recording failed for link %s", link_id)


@router.api_route("/{code}", methods=["GET", "HEAD"])
def redirect_short_url(
    code: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Resolve a public short code and redirect (HTTP 302) to its current destination.
    """
    is_preview = code.endswith("+")
    lookup_code = code[:-1] if is_preview else code

    if not lookup_code or not SHORT_CODE_PATTERN.match(lookup_code):
        raise HTTPException(
            status_code=404,
            detail="Short link not found",
            headers={"Cache-Control": "no-store"},
        )

    rate_headers = check_redirect_rate_limit(db, request, lookup_code)

    result = _lookup_public_link(db, lookup_code)

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Short link not found",
            headers={"Cache-Control": "no-store"},
        )

    if result["deleted_at"] is not None:
        raise HTTPException(
            status_code=410,
            detail="This short link is no longer available",
            headers={"Cache-Control": "no-store"},
        )

    destination_url = result["destination_url"]
    parsed = urlparse(destination_url or "")

    if not destination_url or parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=404,
            detail="Destination not found",
            headers={"Cache-Control": "no-store"},
        )

    if is_preview:
        tenant = (
            db.query(Tenant)
            .filter(Tenant.id == result["tenant_id"])
            .first()
        )
        return {
            "short_code": lookup_code,
            "destination_url": destination_url,
            "company": tenant.workspace_name if tenant else None,
        }

    user_agent = request.headers.get("user-agent")
    if request.method != "HEAD" and not _is_preview_bot(user_agent):
        _record_click_safely(
            db=db,
            link_id=result["id"],
            tenant_id=result["tenant_id"],
            request=request,
        )

    response_headers = {
        "Cache-Control": "private, max-age=90",
        **rate_headers,
    }

    return RedirectResponse(
        url=destination_url,
        status_code=302,
        headers=response_headers,
    )
