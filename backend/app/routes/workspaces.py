
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.dependencies.authentication import get_auth_context
from app.models.model import (
    Workspace,
    WorkspaceMember,
    User,
    Link,
)
from app.schemas.schema import (
    WorkspaceCreateRequest,
    WorkspaceMemberAddRequest,
)


router = APIRouter(
    prefix="/api/v1/workspaces",
    tags=["09. Workspaces"],
)


# --------------------------------------------------
# PERMISSION HELPERS
# --------------------------------------------------

def require_coordinator(user: User) -> None:
    if user.role != "Coordinator":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Coordinators can manage workspaces",
        )


def require_workspace_access(
    db: Session,
    user: User,
    workspace_id: UUID,
) -> Workspace:
    """
    A user can access a workspace only if:
    1. The workspace belongs to their tenant.
    2. The workspace is active.
    3. They are a member of that workspace.
    """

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
        raise HTTPException(404, "Workspace not found")

    workspace = (
        db.query(Workspace)
        .filter(
            Workspace.id == workspace_id,
            Workspace.tenant_id == user.tenant_id,
            Workspace.status == "active",
        )
        .first()
    )

    if not workspace:
        raise HTTPException(404, "Workspace not found")

    return workspace


def get_active_tenant_users(
    db: Session,
    tenant_id: UUID,
    user_ids: list[UUID],
) -> list[User]:
    """
    Validate all requested users before adding any membership.
    Admins are not workspace members.
    """

    if not user_ids:
        return []

    users = (
        db.query(User)
        .filter(
            User.tenant_id == tenant_id,
            User.id.in_(user_ids),
            User.status == "active",
        )
        .all()
    )

    if len(users) != len(user_ids):
        raise HTTPException(
            status_code=422,
            detail="One or more users are unavailable or do not belong to your company",
        )

    if any(user.role == "Admin" for user in users):
        raise HTTPException(
            status_code=422,
            detail="Admins cannot be added to workspaces",
        )

    return users


# --------------------------------------------------
# CREATE WORKSPACE
# --------------------------------------------------

@router.post("", status_code=status.HTTP_201_CREATED)
def create_workspace(
    data: WorkspaceCreateRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_coordinator(actor)

    workspace_name = data.name.strip()

    existing = (
        db.query(Workspace)
        .filter(
            Workspace.tenant_id == actor.tenant_id,
            func.lower(Workspace.name) == workspace_name.lower(),
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=409,
            detail="A workspace with this name already exists",
        )

    # Validate every initial member before writing anything.
    initial_users = get_active_tenant_users(
        db,
        actor.tenant_id,
        data.initial_member_ids,
    )

    try:
        workspace = Workspace(
            tenant_id=actor.tenant_id,
            name=workspace_name,
            description=data.description,
            status="active",
            created_by=actor.id,
        )

        db.add(workspace)
        db.flush()

        # The Coordinator who creates the workspace is automatically
        # included as a workspace member.
        member_ids = {actor.id}

        db.add(
            WorkspaceMember(
                tenant_id=actor.tenant_id,
                workspace_id=workspace.id,
                user_id=actor.id,
                added_by=actor.id,
            )
        )

        for target in initial_users:
            if target.id in member_ids:
                continue

            db.add(
                WorkspaceMember(
                    tenant_id=actor.tenant_id,
                    workspace_id=workspace.id,
                    user_id=target.id,
                    added_by=actor.id,
                )
            )

            member_ids.add(target.id)

        db.commit()

        return {
            "id": str(workspace.id),
            "name": workspace.name,
            "description": workspace.description,
            "status": workspace.status,
            "initial_members_added": len(member_ids) - 1,
        }

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Workspace could not be created because of a conflicting record",
        )

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# LIST WORKSPACES
# --------------------------------------------------

@router.get("")
def list_workspaces(
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    user, _ = auth

    if user.role == "Admin":
        raise HTTPException(
            status_code=403,
            detail="Admins manage company settings from the admin console",
        )

    rows = (
        db.query(
            Workspace,
            func.count(Link.id).label("link_count"),
        )
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Workspace.id,
        )
        .outerjoin(
            Link,
            (Link.workspace_id == Workspace.id)
            & (Link.tenant_id == Workspace.tenant_id)
            & (Link.deleted_at.is_(None)),
        )
        .filter(
            Workspace.tenant_id == user.tenant_id,
            WorkspaceMember.tenant_id == user.tenant_id,
            WorkspaceMember.user_id == user.id,
            Workspace.status == "active",
        )
        .group_by(Workspace.id)
        .order_by(Workspace.created_at.desc())
        .all()
    )

    return [
        {
            "id": str(workspace.id),
            "name": workspace.name,
            "description": workspace.description,
            "status": workspace.status,
            "link_count": link_count,
            "role": user.role,
        }
        for workspace, link_count in rows
    ]


# --------------------------------------------------
# GET ONE WORKSPACE
# --------------------------------------------------

@router.get("/{workspace_id}")
def get_workspace(
    workspace_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    user, _ = auth

    if user.role == "Admin":
        raise HTTPException(404, "Workspace not found")

    workspace = require_workspace_access(
        db,
        user,
        workspace_id,
    )

    link_count = (
        db.query(func.count(Link.id))
        .filter(
            Link.tenant_id == user.tenant_id,
            Link.workspace_id == workspace.id,
            Link.deleted_at.is_(None),
        )
        .scalar()
    )

    return {
        "id": str(workspace.id),
        "name": workspace.name,
        "description": workspace.description,
        "status": workspace.status,
        "link_count": link_count or 0,
        "role": user.role,
    }


# --------------------------------------------------
# LIST WORKSPACE MEMBERS & AVAILABLE USERS
# --------------------------------------------------

@router.get("/{workspace_id}/members")
def list_workspace_members(
    workspace_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    user, _ = auth
    if user.role == "Admin":
        raise HTTPException(404, "Workspace not found")

    require_workspace_access(db, user, workspace_id)

    rows = (
        db.query(WorkspaceMember, User)
        .join(
            User,
            (User.id == WorkspaceMember.user_id)
            & (User.tenant_id == WorkspaceMember.tenant_id),
        )
        .filter(
            WorkspaceMember.tenant_id == user.tenant_id,
            WorkspaceMember.workspace_id == workspace_id,
        )
        .order_by(WorkspaceMember.added_at.asc())
        .all()
    )

    return [
        {
            "id": str(member.id),
            "full_name": member.full_name,
            "email": member.email,
            "role": member.role,
            "status": member.status,
            "added_at": membership.added_at,
        }
        for membership, member in rows
    ]


@router.get("/{workspace_id}/available-users")
def list_available_workspace_users(
    workspace_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_coordinator(actor)

    workspace = (
        db.query(Workspace)
        .filter(
            Workspace.id == workspace_id,
            Workspace.tenant_id == actor.tenant_id,
            Workspace.status == "active",
        )
        .first()
    )
    if not workspace:
        raise HTTPException(404, "Workspace not found")

    existing_ids = {
        row[0]
        for row in db.query(WorkspaceMember.user_id)
        .filter(
            WorkspaceMember.tenant_id == actor.tenant_id,
            WorkspaceMember.workspace_id == workspace_id,
        )
        .all()
    }

    candidates = (
        db.query(User)
        .filter(
            User.tenant_id == actor.tenant_id,
            User.status == "active",
            User.role != "Admin",
        )
        .order_by(User.full_name.asc())
        .all()
    )

    return [
        {
            "id": str(u.id),
            "full_name": u.full_name,
            "email": u.email,
            "role": u.role,
        }
        for u in candidates
        if u.id not in existing_ids
    ]


# --------------------------------------------------
# ADD WORKSPACE MEMBER
# --------------------------------------------------

@router.post(
    "/{workspace_id}/members",
    status_code=status.HTTP_201_CREATED,
)
def add_workspace_member(
    workspace_id: UUID,
    data: WorkspaceMemberAddRequest,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_coordinator(actor)

    workspace = (
        db.query(Workspace)
        .filter(
            Workspace.id == workspace_id,
            Workspace.tenant_id == actor.tenant_id,
            Workspace.status == "active",
        )
        .first()
    )

    if not workspace:
        raise HTTPException(404, "Workspace not found")

    target = (
        db.query(User)
        .filter(
            User.id == data.user_id,
            User.tenant_id == actor.tenant_id,
            User.status == "active",
        )
        .first()
    )

    if not target:
        raise HTTPException(
            status_code=404,
            detail="Active user not found in your company",
        )

    if target.role == "Admin":
        raise HTTPException(
            status_code=422,
            detail="Admins cannot be added to workspaces",
        )

    existing = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.tenant_id == actor.tenant_id,
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == target.id,
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=409,
            detail="User is already a member of this workspace",
        )

    try:
        membership = WorkspaceMember(
            tenant_id=actor.tenant_id,
            workspace_id=workspace_id,
            user_id=target.id,
            added_by=actor.id,
        )

        db.add(membership)
        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="User is already a member of this workspace",
        )

    return {"message": "User added to workspace"}


# --------------------------------------------------
# REMOVE WORKSPACE MEMBER
# --------------------------------------------------

@router.delete("/{workspace_id}/members/{user_id}")
def remove_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_coordinator(actor)

    workspace = (
        db.query(Workspace)
        .filter(
            Workspace.id == workspace_id,
            Workspace.tenant_id == actor.tenant_id,
            Workspace.status == "active",
        )
        .first()
    )

    if not workspace:
        raise HTTPException(404, "Workspace not found")

    membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.tenant_id == actor.tenant_id,
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
        .first()
    )

    if not membership:
        raise HTTPException(404, "Workspace membership not found")

    db.delete(membership)
    db.commit()

    return {"message": "User removed from workspace"}


# --------------------------------------------------
# ARCHIVE WORKSPACE
# --------------------------------------------------

@router.patch("/{workspace_id}/archive")
def archive_workspace(
    workspace_id: UUID,
    auth=Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    actor, _ = auth
    require_coordinator(actor)

    workspace = (
        db.query(Workspace)
        .filter(
            Workspace.id == workspace_id,
            Workspace.tenant_id == actor.tenant_id,
            Workspace.status == "active",
        )
        .first()
    )

    if not workspace:
        raise HTTPException(404, "Workspace not found")

    workspace.status = "archived"
    db.commit()

    return {"message": "Workspace archived"}
