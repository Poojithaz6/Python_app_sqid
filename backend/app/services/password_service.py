from fastapi import HTTPException


# Common breached/weak passwords that meet complexity rules yet appear in leaks.
COMMON_BREACHED_PASSWORDS = {
    "password@123",
    "password@1234",
    "password123!",
    "p@ssw0rd1234",
    "admin@123456",
    "welcome@1234",
    "qwerty@12345",
    "changeme@123",
    "letmein@1234",
    "snip@secure1234",
    "1234567890a!",
}


def check_password(password: str, email: str | None = None):
    """Validate the password against SNIP's password rules (FR-A8)."""

    if len(password) < 12:
        raise HTTPException(
            400,
            "Password must contain at least 12 characters",
        )

    if not any(c.isupper() for c in password):
        raise HTTPException(
            400,
            "Password needs an uppercase letter",
        )

    if not any(c.islower() for c in password):
        raise HTTPException(
            400,
            "Password needs a lowercase letter",
        )

    if not any(c.isdigit() for c in password):
        raise HTTPException(
            400,
            "Password needs a number",
        )

    if not any(not c.isalnum() for c in password):
        raise HTTPException(
            400,
            "Password needs a special character",
        )

    if email and password.strip().lower() == email.strip().lower():
        raise HTTPException(
            400,
            "Password cannot be the same as your email address",
        )

    if password.strip().lower() in COMMON_BREACHED_PASSWORDS:
        raise HTTPException(
            400,
            "This password is too common. Please choose a stronger password",
        )
