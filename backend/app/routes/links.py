import json
import logging
import re
import secrets
import string
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_snip_public_base_url
from app.core.constants import (
    AUTO_SHORT_CODE_LENGTH,
    DEFAULT_SHARE_DAYS,
    LINK_TRASH_RETENTION_DAYS,
    RESERVED_SHORT_CODES,
)
from app.db.database import get_db
from app.dependencies.authentication import get_auth_context, set_rls_context
from app.models.model import Click, Link, LinkShare, User, Workspace, WorkspaceMember
from app.services.auth_service import now_utc
from app.services.qr_service import (
    fetch_qr_bytes,
    generate_and_store_link_qrs,
    generate_qr_and_upload,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/links",
    tags=["08. Links"],
)

ALIAS_PATTERN = re.compile(r"^[a-zA-Z0-9-]+$")
BASE62_ALPHABET = string.ascii_letters + string.digits


# --------------------------------------------------
# REQUEST SCHEMAS
# --------------------------------------------------

class LinkCreateRequest(BaseModel):
    destination_url: HttpUrl
    workspace_id: UUID
    custom_alias: str | None = Field(default=None, min_length=1, max_length=40)
    title: str | None = Field(default=None, max_length=200)
    tags: list[str] | None = None


class LinkUpdateRequest(BaseModel):
    destination_url: HttpUrl | None = None
    title: str | None = Field(default=None, max_length=200)
    tags: list[str] | None = None


class LinkShareCreateRequest(BaseModel):
    user_id: UUID
    expires_at: datetime | None = None


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def check_workspace_membership(
    db: Session,
    user: User,
    workspace_id: UUID,
) -> None:
    membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.tenant_id == user.tenant_id,
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
        .first()
    )

    if not membership:
        raise HTTPException(
            status_code=403,
            detail="You are not a member of this workspace",
        )


def is_workspace_member(
    db: Session,
    user: User,
    workspace_id: UUID,
) -> bool:
    return (
        db.query(WorkspaceMember.id)
        .filter(
            WorkspaceMember.tenant_id == user.tenant_id,
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
        .first()
        is not None
    )


def generate_short_code(length: int = AUTO_SHORT_CODE_LENGTH) -> str:
    """Generate a URL-safe base62 random short code (FR-L1)."""
    return "".join(secrets.choice(BASE62_ALPHABET) for _ in range(length))


def validate_destination_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=422,
            detail="Destination must be a valid HTTP or HTTPS URL",
        )


def validate_custom_alias(alias: str, user_role: str) -> str:
    cleaned = alias.strip()
    if not cleaned or len(cleaned) > 40 or not ALIAS_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=422,
            detail="Custom alias must contain only letters, numbers, and hyphens (1-40 chars)",
        )
    if cleaned.lower() in RESERVED_SHORT_CODES:
        raise HTTPException(
            status_code=422,
            detail="This alias is reserved",
        )
    if len(cleaned) <= 3 and user_role != "Coordinator":
        raise HTTPException(
            status_code=403,
            detail="Aliases of 3 characters or fewer are restricted to Coordinators",
        )
    return cleaned


def _serialize_tags(tags: list[str] | None) -> str | None:
    if tags is None:
        return None
    cleaned = [t.strip() for t in tags if t and t.strip()]
    return json.dumps(cleaned)


def _deserialize_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except ValueError:
        pass
    return [t.strip() for t in raw.split(",") if t.strip()]


def require_link_creation_permission(user: User) -> None:
    if user.role not in ("Member", "Coordinator"):
        raise HTTPException(
            status_code=403,
            detail="Only Members and Coordinators can create links",
        )


def require_link_manage_permission(user: User, link: Link, action: str) -> None:
    if user.role == "Coordinator":
        return
    if user.role == "Member":
        if link.created_by != user.id:
            raise HTTPException(
                status_code=403,
                detail=f"Members can {action} only their own links",
            )
        return
    raise HTTPException(
        status_code=403,
        detail=f"You do not have permission to {action} links",
    )


def get_short_url(short_code: str) -> str:
    return f"{get_snip_public_base_url()}/{short_code}"


def _active_share_for_user(
    db: Session,
    user: User,
    link_id: UUID,
) -> LinkShare | None:
    share = (
        db.query(LinkShare)
        .filter(
            LinkShare.tenant_id == user.tenant_id,
            LinkShare.link_id == link_id,
            LinkShare.user_id == user.id,
            LinkShare.revoked_at.is_(None),
        )
        .first()
    )
    if not share:
        return None

    expiry = share.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if now_utc() >= expiry:
        return None

    return share


def require_link_read_access(
    db: Session,
    user: User,
    link_id: UUID,
    include_trashed: bool = False,
) -> Link:
    if user.role == "Admin":
        raise HTTPException(
            status_code=403,
            detail="Admins manage company settings from the admin console",
        )

    query = db.query(Link).filter(
        Link.id == link_id,
        Link.tenant_id == user.tenant_id,
    )
    if not include_trashed:
        query = query.filter(Link.deleted_at.is_(None))

    link = query.first()
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    if is_workspace_member(db, user, link.workspace_id):
        return link

    if not include_trashed and _active_share_for_user(db, user, link.id):
        return link

    raise HTTPException(status_code=404, detail="Link not found")


def _link_dict(link: Link) -> dict:
    return {
        "id": str(link.id),
        "short_code": link.short_code,
        "short_url": get_short_url(link.short_code),
        "destination_url": link.destination_url,
        "title": link.title,
        "tags": _deserialize_tags(link.tags),
        "qr_code_url": link.qr_code_url,
        "qr_object_key": link.qr_object_key,
        "qr_svg_object_key": link.qr_svg_object_key,
        "qr_generated_at": link.qr_generated_at,
        "workspace_id": str(link.workspace_id),
        "created_by": str(link.created_by),
        "created_at": link.created_at,
        "updated_at": link.updated_at,
        "deleted_at": link.deleted_at,
    }


def _enrich_links(db: Session, tenant_id: UUID, links: list[Link]) -> list[dict]:
    if not links:
        return []

    link_ids = [link.id for link in links]
    creator_ids = list({link.created_by for link in links})
    workspace_ids = list({link.workspace_id for link in links})

    creators = {
        u.id: u
        for u in db.query(User)
        .filter(User.tenant_id == tenant_id, User.id.in_(creator_ids))
        .all()
    }
    workspaces = {
        w.id: w
        for w in db.query(Workspace)
        .filter(Workspace.tenant_id == tenant_id, Workspace.id.in_(workspace_ids))
        .all()
    }
    click_counts = {
        link_id: int(total)
        for link_id, total in db.query(Click.link_id, func.count(Click.id))
        .filter(Click.tenant_id == tenant_id, Click.link_id.in_(link_ids))
        .group_by(Click.link_id)
        .all()
    }

    enriched = []
    for link in links:
        owner = creators.get(link.created_by)
        workspace = workspaces.get(link.workspace_id)
        enriched.append({
            **_link_dict(link),
            "owner_name": owner.full_name if owner else None,
            "owner_email": owner.email if owner else None,
            "workspace_name": workspace.name if workspace else None,
            "click_count": click_counts.get(link.id, 0),
        })
    return enriched


def attach_qr_code(db: Session, link: Link, commit_changes: bool = True) -> bool:
    """
    Generate PNG and SVG QR codes for the short URL and store metadata on link.
    Best effort: a MinIO failure must not break link creation.
    """
    short_url = get_short_url(link.short_code)
    try:
        qr_meta = generate_and_store_link_qrs(short_url, link.short_code)
        link.qr_code_url = qr_meta["qr_code_url"]
        link.qr_object_key = qr_meta["qr_object_key"]
        link.qr_svg_object_key = qr_meta["qr_svg_object_key"]
        link.qr_generated_at = now_utc()

        if commit_changes:
            db.commit()
        return True
    except Exception:
        if commit_changes:
            db.rollback()
        logger.exception("QR generation failed for link %s", link.id)
        return False


# --------------------------------------------------
# CREATE SHORT LINK
# --------------------------------------------------

@router.post("", status_code=status.HTTP_201_CREATED)
def create_link(
    data: LinkCreateRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    require_link_creation_permission(current_user)
    validate_destination_url(str(data.destination_url))

    workspace = (
        db.query(Workspace)
        .filter(
            Workspace.id == data.workspace_id,
            Workspace.tenant_id == current_user.tenant_id,
            Workspace.status == "active",
        )
        .first()
    )

    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")

    check_workspace_membership(db, current_user, data.workspace_id)

    if data.custom_alias is not None:
        alias = validate_custom_alias(data.custom_alias, current_user.role)
        if db.query(Link.id).filter(Link.short_code == alias).first():
            raise HTTPException(status_code=409, detail="Short code already taken")

        link = Link(
            tenant_id=current_user.tenant_id,
            workspace_id=data.workspace_id,
            created_by=current_user.id,
            short_code=alias,
            destination_url=str(data.destination_url),
            title=data.title.strip() if data.title else None,
            tags=_serialize_tags(data.tags),
        )
        try:
            db.add(link)
            db.flush()
            attach_qr_code(db, link, commit_changes=False)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="Short code already taken")
        except Exception:
            db.rollback()
            raise

        return {
            "message": "Short link created successfully",
            **_link_dict(link),
        }

    for _ in range(5):
        short_code = generate_short_code()

        if db.query(Link.id).filter(Link.short_code == short_code).first():
            continue

        link = Link(
            tenant_id=current_user.tenant_id,
            workspace_id=data.workspace_id,
            created_by=current_user.id,
            short_code=short_code,
            destination_url=str(data.destination_url),
            title=data.title.strip() if data.title else None,
            tags=_serialize_tags(data.tags),
        )

        try:
            db.add(link)
            db.flush()
            attach_qr_code(db, link, commit_changes=False)
            db.commit()

            return {
                "message": "Short link created successfully",
                **_link_dict(link),
            }

        except IntegrityError:
            db.rollback()
            set_rls_context(db, user=current_user)

        except Exception:
            db.rollback()
            raise

    raise HTTPException(
        status_code=503,
        detail="Unable to generate a unique short code. Please try again.",
    )


# --------------------------------------------------
# LIST LINKS & SHARED WITH ME
# --------------------------------------------------

@router.get("")
def list_links(
    workspace_id: UUID | None = None,
    search: str | None = None,
    include_trashed: bool = Query(default=False),
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    if current_user.role == "Admin":
        raise HTTPException(
            status_code=403,
            detail="Admins manage company settings from the admin console",
        )

    member_workspace_ids = [
        row[0]
        for row in db.query(WorkspaceMember.workspace_id)
        .filter(
            WorkspaceMember.tenant_id == current_user.tenant_id,
            WorkspaceMember.user_id == current_user.id,
        )
        .all()
    ]

    current_time = now_utc()
    shared_link_ids = []
    if not include_trashed:
        shared_link_ids = [
            row[0]
            for row in db.query(LinkShare.link_id)
            .filter(
                LinkShare.tenant_id == current_user.tenant_id,
                LinkShare.user_id == current_user.id,
                LinkShare.revoked_at.is_(None),
                LinkShare.expires_at > current_time,
            )
            .all()
        ]

    if workspace_id is not None:
        if workspace_id not in member_workspace_ids:
            raise HTTPException(status_code=404, detail="Workspace not found")
        access_filter = Link.workspace_id == workspace_id
    else:
        conditions = []
        if member_workspace_ids:
            conditions.append(Link.workspace_id.in_(member_workspace_ids))
        if shared_link_ids:
            conditions.append(Link.id.in_(shared_link_ids))
        if not conditions:
            return []
        access_filter = or_(*conditions)

    query = db.query(Link).filter(
        Link.tenant_id == current_user.tenant_id,
        access_filter,
    )

    if include_trashed:
        query = query.filter(Link.deleted_at.isnot(None))
    else:
        query = query.filter(Link.deleted_at.is_(None))

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Link.short_code.ilike(term),
                Link.destination_url.ilike(term),
                Link.title.ilike(term),
            )
        )

    links = query.order_by(Link.created_at.desc()).all()
    return _enrich_links(db, current_user.tenant_id, links)


@router.get("/share-recipients")
def list_share_recipients(
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth
    if current_user.role not in ("Coordinator", "Member"):
        raise HTTPException(
            status_code=403,
            detail="Only Coordinators and Members can share links",
        )

    viewers = (
        db.query(User)
        .filter(
            User.tenant_id == current_user.tenant_id,
            User.status == "active",
            User.role == "Viewer",
        )
        .order_by(User.full_name.asc())
        .all()
    )
    return [
        {
            "id": str(v.id),
            "full_name": v.full_name,
            "email": v.email,
        }
        for v in viewers
    ]


@router.get("/shared-with-me")
def list_shared_links(
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    if current_user.role == "Admin":
        raise HTTPException(
            status_code=403,
            detail="Admins manage company settings from the admin console",
        )

    current_time = now_utc()
    rows = (
        db.query(LinkShare, Link, User)
        .join(
            Link,
            (Link.id == LinkShare.link_id) & (Link.tenant_id == LinkShare.tenant_id),
        )
        .join(User, User.id == LinkShare.shared_by)
        .filter(
            LinkShare.tenant_id == current_user.tenant_id,
            LinkShare.user_id == current_user.id,
            LinkShare.revoked_at.is_(None),
            LinkShare.expires_at > current_time,
            Link.deleted_at.is_(None),
        )
        .order_by(LinkShare.created_at.desc())
        .all()
    )

    enriched_by_id = {
        item["id"]: item
        for item in _enrich_links(db, current_user.tenant_id, [link for _, link, _ in rows])
    }

    return [
        {
            **enriched_by_id[str(link.id)],
            "shared_by": {
                "id": str(sharer.id),
                "full_name": sharer.full_name,
                "email": sharer.email,
            },
            "share_expires_at": share.expires_at,
        }
        for share, link, sharer in rows
    ]


# --------------------------------------------------
# GET SINGLE LINK DETAIL
# --------------------------------------------------

@router.get("/{link_id}")
def get_link_detail(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth
    link = require_link_read_access(db, current_user, link_id)
    return _enrich_links(db, current_user.tenant_id, [link])[0]


# --------------------------------------------------
# UPDATE DESTINATION URL / METADATA
# --------------------------------------------------

@router.patch("/{link_id}")
def update_link(
    link_id: UUID,
    data: LinkUpdateRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    if data.destination_url is None and data.title is None and data.tags is None:
        raise HTTPException(
            status_code=422,
            detail="At least one field must be provided to update",
        )

    if data.destination_url is not None:
        validate_destination_url(str(data.destination_url))

    link = (
        db.query(Link)
        .filter(
            Link.id == link_id,
            Link.tenant_id == current_user.tenant_id,
            Link.deleted_at.is_(None),
        )
        .first()
    )

    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    check_workspace_membership(db, current_user, link.workspace_id)
    require_link_manage_permission(current_user, link, "edit")

    if data.destination_url is not None:
        link.destination_url = str(data.destination_url)
    if data.title is not None:
        link.title = data.title.strip() or None
    if data.tags is not None:
        link.tags = _serialize_tags(data.tags)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Link updated successfully",
        **_link_dict(link),
    }


# --------------------------------------------------
# SOFT DELETE (TRASH) AND RESTORE
# --------------------------------------------------

@router.delete("/{link_id}")
def delete_link(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    link = (
        db.query(Link)
        .filter(
            Link.id == link_id,
            Link.tenant_id == current_user.tenant_id,
            Link.deleted_at.is_(None),
        )
        .first()
    )

    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    check_workspace_membership(db, current_user, link.workspace_id)
    require_link_manage_permission(current_user, link, "delete")

    link.deleted_at = now_utc()
    db.commit()

    return {
        "message": "Link moved to Trash",
        "id": str(link.id),
        "deleted_at": link.deleted_at,
    }


@router.post("/{link_id}/restore")
def restore_link(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    link = (
        db.query(Link)
        .filter(
            Link.id == link_id,
            Link.tenant_id == current_user.tenant_id,
            Link.deleted_at.isnot(None),
        )
        .first()
    )

    if not link:
        raise HTTPException(status_code=404, detail="Trashed link not found")

    check_workspace_membership(db, current_user, link.workspace_id)
    require_link_manage_permission(current_user, link, "restore")

    deleted_at = link.deleted_at
    if deleted_at.tzinfo is None:
        deleted_at = deleted_at.replace(tzinfo=timezone.utc)

    if now_utc() - deleted_at > timedelta(days=LINK_TRASH_RETENTION_DAYS):
        raise HTTPException(
            status_code=410,
            detail="Link retention period (30 days) has expired",
        )

    link.deleted_at = None
    db.commit()

    return {
        "message": "Link restored successfully",
        **_link_dict(link),
    }


# --------------------------------------------------
# SINGLE-LINK SHARING WITH VIEWERS (AC7, FR-S1..S5)
# --------------------------------------------------

@router.get("/{link_id}/shares")
def list_link_shares(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    link = (
        db.query(Link)
        .filter(
            Link.id == link_id,
            Link.tenant_id == current_user.tenant_id,
            Link.deleted_at.is_(None),
        )
        .first()
    )

    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    check_workspace_membership(db, current_user, link.workspace_id)
    require_link_manage_permission(current_user, link, "view shares for")

    rows = (
        db.query(LinkShare, User)
        .join(
            User,
            (User.id == LinkShare.user_id) & (User.tenant_id == LinkShare.tenant_id),
        )
        .filter(
            LinkShare.tenant_id == current_user.tenant_id,
            LinkShare.link_id == link.id,
            LinkShare.revoked_at.is_(None),
        )
        .order_by(LinkShare.created_at.desc())
        .all()
    )

    current_time = now_utc()
    result = []
    for share, recipient in rows:
        expiry = share.expires_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        result.append({
            "share_id": str(share.id),
            "user_id": str(recipient.id),
            "full_name": recipient.full_name,
            "email": recipient.email,
            "expires_at": share.expires_at,
            "created_at": share.created_at,
            "is_expired": current_time >= expiry,
        })
    return result


@router.post("/{link_id}/shares", status_code=status.HTTP_201_CREATED)
def share_link(
    link_id: UUID,
    data: LinkShareCreateRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    link = (
        db.query(Link)
        .filter(
            Link.id == link_id,
            Link.tenant_id == current_user.tenant_id,
            Link.deleted_at.is_(None),
        )
        .first()
    )

    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    check_workspace_membership(db, current_user, link.workspace_id)
    require_link_manage_permission(current_user, link, "share")

    target_user = (
        db.query(User)
        .filter(
            User.id == data.user_id,
            User.tenant_id == current_user.tenant_id,
        )
        .first()
    )

    if (
        not target_user
        or target_user.status != "active"
        or target_user.role != "Viewer"
    ):
        raise HTTPException(
            status_code=422,
            detail="Links can only be shared with an active Viewer in your company",
        )

    current_time = now_utc()
    expires_at = data.expires_at or (current_time + timedelta(days=DEFAULT_SHARE_DAYS))
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= current_time:
        raise HTTPException(
            status_code=422,
            detail="Share expiration must be in the future",
        )

    existing_share = (
        db.query(LinkShare)
        .filter(
            LinkShare.tenant_id == current_user.tenant_id,
            LinkShare.link_id == link.id,
            LinkShare.user_id == target_user.id,
        )
        .first()
    )

    if existing_share:
        existing_share.shared_by = current_user.id
        existing_share.expires_at = expires_at
        existing_share.revoked_at = None
        share = existing_share
    else:
        share = LinkShare(
            tenant_id=current_user.tenant_id,
            link_id=link.id,
            user_id=target_user.id,
            shared_by=current_user.id,
            expires_at=expires_at,
        )
        db.add(share)

    db.commit()

    return {
        "message": "Link shared successfully",
        "share_id": str(share.id),
        "link_id": str(link.id),
        "user_id": str(target_user.id),
        "expires_at": share.expires_at,
    }


@router.delete("/{link_id}/shares/{user_id}")
def revoke_link_share(
    link_id: UUID,
    user_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth

    link = (
        db.query(Link)
        .filter(
            Link.id == link_id,
            Link.tenant_id == current_user.tenant_id,
            Link.deleted_at.is_(None),
        )
        .first()
    )

    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    check_workspace_membership(db, current_user, link.workspace_id)
    require_link_manage_permission(current_user, link, "manage shares for")

    share = (
        db.query(LinkShare)
        .filter(
            LinkShare.tenant_id == current_user.tenant_id,
            LinkShare.link_id == link.id,
            LinkShare.user_id == user_id,
            LinkShare.revoked_at.is_(None),
        )
        .first()
    )

    if not share:
        raise HTTPException(status_code=404, detail="Active share not found")

    share.revoked_at = now_utc()
    db.commit()

    return {"message": "Link share revoked"}


# --------------------------------------------------
# QR CODE METADATA & DOWNLOAD (PNG / SVG)
# --------------------------------------------------

def _can_update_link_row(user: User, link: Link) -> bool:
    return user.role == "Coordinator" or (
        user.role == "Member" and link.created_by == user.id
    )


@router.get("/{link_id}/qr")
def get_link_qr(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth
    link = require_link_read_access(db, current_user, link_id)

    if not link.qr_code_url:
        if _can_update_link_row(current_user, link):
            attach_qr_code(db, link, commit_changes=True)
        else:
            try:
                qr_meta = generate_and_store_link_qrs(
                    get_short_url(link.short_code),
                    link.short_code,
                )
                return {
                    "id": str(link.id),
                    "short_url": get_short_url(link.short_code),
                    "qr_code_url": qr_meta["qr_code_url"],
                    "qr_object_key": qr_meta["qr_object_key"],
                    "qr_svg_object_key": qr_meta["qr_svg_object_key"],
                }
            except Exception:
                logger.exception("QR generation failed for link %s", link.id)
                raise HTTPException(status_code=503, detail="QR code generation failed")

    if not link.qr_code_url:
        raise HTTPException(status_code=503, detail="QR code generation failed")

    return {
        "id": str(link.id),
        "short_url": get_short_url(link.short_code),
        "qr_code_url": link.qr_code_url,
        "qr_object_key": link.qr_object_key,
        "qr_svg_object_key": link.qr_svg_object_key,
    }


def _serve_qr_image(
    db: Session,
    current_user: User,
    link_id: UUID,
    fmt: str,
) -> Response:
    link = require_link_read_access(db, current_user, link_id)
    short_url = get_short_url(link.short_code)
    object_key = (
        link.qr_object_key if fmt == "png" else link.qr_svg_object_key
    ) or f"qr-codes/{link.short_code}.{fmt}"
    media_type = "image/png" if fmt == "png" else "image/svg+xml"

    try:
        payload = fetch_qr_bytes(object_key)
    except Exception:
        try:
            qr_url = generate_qr_and_upload(
                short_url,
                name=link.short_code,
                file_format=fmt,
            )
            if _can_update_link_row(current_user, link):
                if fmt == "png":
                    link.qr_code_url = qr_url
                    link.qr_object_key = object_key
                else:
                    link.qr_svg_object_key = object_key
                link.qr_generated_at = link.qr_generated_at or now_utc()
                db.commit()
            payload = fetch_qr_bytes(object_key)
        except Exception as exc:
            db.rollback()
            logger.exception("MinIO QR retrieval/upload failed for link %s", link.id)
            raise HTTPException(
                status_code=503,
                detail="QR storage service is unavailable",
            ) from exc

    return Response(
        content=payload,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{link.short_code}.{fmt}"',
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/{link_id}/qr.png")
def download_link_qr_png(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth
    return _serve_qr_image(db, current_user, link_id, "png")


@router.get("/{link_id}/qr.svg")
def download_link_qr_svg(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth
    return _serve_qr_image(db, current_user, link_id, "svg")


# --------------------------------------------------
# LINK CLICK STATS (FR-L6)
# --------------------------------------------------

@router.get("/{link_id}/stats")
def get_link_stats(
    link_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    current_user, _ = auth
    link = require_link_read_access(db, current_user, link_id)

    total_clicks = (
        db.query(func.count(Click.id))
        .filter(
            Click.tenant_id == current_user.tenant_id,
            Click.link_id == link.id,
        )
        .scalar()
        or 0
    )

    top_referrers = (
        db.query(Click.referrer, func.count(Click.id).label("count"))
        .filter(
            Click.tenant_id == current_user.tenant_id,
            Click.link_id == link.id,
            Click.referrer.isnot(None),
        )
        .group_by(Click.referrer)
        .order_by(func.count(Click.id).desc())
        .limit(10)
        .all()
    )

    recent_clicks = (
        db.query(Click)
        .filter(
            Click.tenant_id == current_user.tenant_id,
            Click.link_id == link.id,
        )
        .order_by(Click.clicked_at.desc())
        .limit(10)
        .all()
    )

    return {
        "link_id": str(link.id),
        "short_code": link.short_code,
        "short_url": get_short_url(link.short_code),
        "destination_url": link.destination_url,
        "total_clicks": int(total_clicks),
        "top_referrers": [
            {"referrer": ref, "clicks": int(count)}
            for ref, count in top_referrers
        ],
        "recent_clicks": [
            {
                "clicked_at": c.clicked_at,
                "referrer": c.referrer,
            }
            for c in recent_clicks
        ],
    }
