"""
Central application constants.

Keep security and expiry limits here so that the routes and services
use the same values.
"""

PERSONAL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.in",
    "ymail.com",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "icloud.com",
    "protonmail.com",
    "proton.me",
    "aol.com",
    "gmx.com",
    "mail.com",
}

# OTP
OTP_MINUTES = 10
MAX_OTP_ATTEMPTS = 5
OTP_LENGTH = 6

# Invitations
ALLOWED_INVITATION_HOURS = (24, 48, 168)
INVITATION_HOURS = 48
MAX_INVITATION_RESENDS_PER_DAY = 5

# Password reset
RESET_TOKEN_MINUTES = 30

# Sessions
SESSION_MINUTES = 30

# Link behavior
DEFAULT_SHARE_DAYS = 30
LINK_TRASH_RETENTION_DAYS = 30
AUTO_SHORT_CODE_LENGTH = 7
RESERVED_SHORT_CODES = {
    "admin",
    "api",
    "auth",
    "login",
    "logout",
    "register",
    "signup",
    "signin",
    "docs",
    "redoc",
    "openapi.json",
    "health",
    "links",
    "workspaces",
    "users",
    "invitations",
    "trash",
    "static",
    "assets",
}

# Rate limiting (PRD Section 11)
REDIRECT_IP_RATE_LIMIT = 300
REDIRECT_CODE_RATE_LIMIT = 5000
AUTH_IP_RATE_LIMIT = 5
AUTH_EMAIL_RATE_LIMIT = 20
AUTH_RATE_WINDOW_MINUTES = 15
API_USER_RATE_LIMIT = 120
RATE_LIMIT_CLEANUP_MINUTES = 10

# Public redirect configuration
SHORT_LINK_BASE_URL = "https://snip.to"