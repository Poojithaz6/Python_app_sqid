
from fastapi import APIRouter

from app.routes import auth
from app.routes import users
from app.routes import invitations
from app.routes import google_auth

# Central router for all SNIP APIs
api_router = APIRouter()


# Authentication APIs
api_router.include_router(auth.router)

# User management APIs
api_router.include_router(users.router)

# Invitation APIs
api_router.include_router(invitations.router)

# Google OAuth APIs
api_router.include_router(google_auth.router)

