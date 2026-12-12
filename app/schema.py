
from enum import Enum
from pydantic import BaseModel, EmailStr, Field, field_validator


class Role(str, Enum):
    ADMIN = "Admin"
    COORDINATOR = "Coordinator"
    MEMBER = "Member"
    VIEWER = "Viewer"


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    workspace_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=12)
    accept_terms: bool

    @field_validator("accept_terms")
    @classmethod
    def terms_must_be_accepted(cls, value):
        if value is not True:
            raise ValueError("You must accept the terms and conditions")
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        if not any(c.isupper() for c in value):
            raise ValueError("Password needs an uppercase letter")
        if not any(c.islower() for c in value):
            raise ValueError("Password needs a lowercase letter")
        if not any(c.isdigit() for c in value):
            raise ValueError("Password needs a number")
        if not any(not c.isalnum() for c in value):
            raise ValueError("Password needs a special character")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    new_password: str = Field(min_length=12)


class CreateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: Role


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    role: Role
    status: str

    class Config:
        from_attributes = True

class VerifyEmailRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=6, max_length=6)


class Verify2FARequest(BaseModel):
    challenge_token: str
    code: str = Field(min_length=6, max_length=6)