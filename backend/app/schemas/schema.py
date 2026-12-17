
import re
from enum import Enum
from uuid import UUID

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    ConfigDict,
    field_validator,
)


# --------------------------------------------------
# ROLES
# --------------------------------------------------

class Role(str, Enum):
    ADMIN = "Admin"
    COORDINATOR = "Coordinator"
    MEMBER = "Member"
    VIEWER = "Viewer"


# --------------------------------------------------
# COMMON VALIDATION
# --------------------------------------------------

def validate_password(value: str) -> str:
    if not any(char.isupper() for char in value):
        raise ValueError("Password needs an uppercase letter")

    if not any(char.islower() for char in value):
        raise ValueError("Password needs a lowercase letter")

    if not any(char.isdigit() for char in value):
        raise ValueError("Password needs a number")

    if not any(not char.isalnum() for char in value):
        raise ValueError("Password needs a special character")

    return value


# --------------------------------------------------
# REGISTRATION
# --------------------------------------------------

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    workspace_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=12, max_length=128)
    accept_terms: bool

    @field_validator("full_name", "workspace_name")
    @classmethod
    def validate_names(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)

    @field_validator("accept_terms")
    @classmethod
    def check_terms(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the terms and conditions")

        return value


# --------------------------------------------------
# LOGIN AND OTP
# --------------------------------------------------

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RequestOTPRequest(BaseModel):
    email: EmailStr


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(pattern=r"^\d{6}$")


# --------------------------------------------------
# PASSWORD MANAGEMENT
# --------------------------------------------------

class ChangePasswordRequest(BaseModel):
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)


# --------------------------------------------------
# USER INVITATIONS
# --------------------------------------------------

class CreateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: Role
    invitation_expiry_hours: int = Field(default=24)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Full name cannot be empty")

        return value

    @field_validator("invitation_expiry_hours")
    @classmethod
    def check_expiry(cls, value: int) -> int:
        if value not in (24, 48, 168):
            raise ValueError(
                "Invitation expiry must be 24, 48, or 168 hours"
            )

        return value


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=20)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password(value)


# --------------------------------------------------
# WORKSPACES
# --------------------------------------------------

class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)

    # Optional initial people to add while creating the workspace.
    initial_member_ids: list[UUID] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def validate_workspace_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Workspace name cannot be empty")

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None

    @field_validator("initial_member_ids")
    @classmethod
    def validate_initial_members(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Duplicate users are not allowed")

        return value


class WorkspaceMemberAddRequest(BaseModel):
    user_id: UUID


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


class WorkspaceResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    status: str
