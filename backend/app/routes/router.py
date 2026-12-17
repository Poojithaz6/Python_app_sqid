
from fastapi import APIRouter

from app.routes import (
    auth,
    users,
    invitations,
    google_auth,
    links,
    workspaces,
    redirects,
)


# Central router for all SNIP APIs.
api_router = APIRouter()


# Authentication and account management
api_router.include_router(auth.router)
api_router.include_router(google_auth.router)
api_router.include_router(google_auth.legacy_router)

# Users and invitations
api_router.include_router(users.router)
api_router.include_router(invitations.router)

# Workspaces and authenticated link management
api_router.include_router(workspaces.router)
api_router.include_router(links.router)

# Public short URL redirects
api_router.include_router(redirects.router)
