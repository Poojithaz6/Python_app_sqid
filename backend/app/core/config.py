
import os
from dotenv import load_dotenv

load_dotenv()

# ==========================================
# Database
# ==========================================
DATABASE_URL = os.getenv("DATABASE_URL")


# ==========================================
# SMTP email configuration
# ==========================================
SMTP_HOST = os.getenv("SMTP_HOST", "127.0.0.1")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "snip@localhost")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")

# Mailpit uses no TLS or SSL by default
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "false").lower() == "true"
SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "false").lower() == "true"


# ==========================================
# Frontend
# ==========================================
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

# Public FastAPI URL for shortened links
SNIP_PUBLIC_BASE_URL = os.getenv(
    "SNIP_PUBLIC_BASE_URL",
    "https://compost-veal-capture.ngrok-free.dev"
)

# Trusted reverse proxy toggle for X-Forwarded-For rate-limit IP extraction
TRUST_PROXY_HEADERS = os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true"


def get_snip_public_base_url() -> str:
    """Return the configured public base URL for short links."""
    return (os.getenv("SNIP_PUBLIC_BASE_URL") or SNIP_PUBLIC_BASE_URL).rstrip("/")


# ==========================================
# Google OAuth / OIDC
# ==========================================
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")


# ==========================================
# SNIP JWT / Encryption
# ==========================================
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
FERNET_KEY = os.getenv("FERNET_KEY")


# ==========================================
# Cookie configuration
# ==========================================
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").lower()


# ==========================================
# MinIO / QR storage
# ==========================================
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY")

MINIO_BUCKET = os.getenv("MINIO_BUCKET", "snip-qr-codes")

MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

MINIO_PUBLIC_BASE_URL = os.getenv(
    "MINIO_PUBLIC_BASE_URL",
    "http://localhost:9000"
)
