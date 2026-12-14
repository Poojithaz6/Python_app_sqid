
from fastapi import HTTPException


def check_password(password: str):
    """Validate the password against SNIP's password rules."""

    if len(password) < 12:
        raise HTTPException(
            400,
            "Password must contain at least 12 characters"
        )

    if not any(c.isupper() for c in password):
        raise HTTPException(
            400,
            "Password needs an uppercase letter"
        )

    if not any(c.islower() for c in password):
        raise HTTPException(
            400,
            "Password needs a lowercase letter"
        )

    if not any(c.isdigit() for c in password):
        raise HTTPException(
            400,
            "Password needs a number"
        )

    if not any(not c.isalnum() for c in password):
        raise HTTPException(
            400,
            "Password needs a special character"
        )
