
import re
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator


# --------------------------------------------------
# ROLES (RBAC)
# --------------------------------------------------

class Role(str, Enum):
    ADMIN = "Admin"
    COORDINATOR = "Coordinator"
    MEMBER = "Member"
    VIEWER = "Viewer"


# --------------------------------------------------
# COMMON PASSWORD VALIDATION
# --------------------------------------------------

def validate_password(value: str) -> str:
    if not any(c.isupper() for c in value):
        raise ValueError("Password needs an uppercase letter")
    if not any(c.islower() for c in value):
        raise ValueError("Password needs a lowercase letter")
    if not any(c.isdigit() for c in value):
        raise ValueError("Password needs a number")
    if not any(not c.isalnum() for c in value):
        raise ValueError("Password needs a special character")
    return value


# --------------------------------------------------
# WORKSPACE REGISTRATION
# --------------------------------------------------

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    workspace_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=12)
    accept_terms: bool

    @field_validator("password")
    @classmethod
    def check_password(cls, value):
        return validate_password(value)

    @field_validator("accept_terms")
    @classmethod
    def check_terms(cls, value):
        if not value:
            raise ValueError("You must accept the terms and conditions")
        return value


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RequestOTPRequest(BaseModel):
    email: EmailStr


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(pattern=r"^\d{6}$")


# --------------------------------------------------
# PASSWORD MANAGEMENT
# --------------------------------------------------

class ChangePasswordRequest(BaseModel):
    new_password: str = Field(min_length=12)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value):
        return validate_password(value)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20)
    new_password: str = Field(min_length=12)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value):
        return validate_password(value)


# --------------------------------------------------
# EMPLOYEE INVITATIONS AND USER CREATION
# --------------------------------------------------

class CreateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: Role
    invitation_expiry_hours: int = Field(default=24)

    @field_validator("invitation_expiry_hours")
    @classmethod
    def check_expiry(cls, value):
        if value not in (24, 48, 168):
            raise ValueError("Invitation expiry must be 24, 48, or 168 hours")
        return value


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=20)
    password: str = Field(min_length=12)

    @field_validator("password")
    @classmethod
    def check_password(cls, value):
        return validate_password(value)


# --------------------------------------------------
# API RESPONSES
# --------------------------------------------------

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: EmailStr
    role: Role
    status: str
