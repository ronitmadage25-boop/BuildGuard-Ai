"""Pydantic v2 DTOs for authentication, user profiles, and employee management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    client_type: Literal["WEB_ADMIN", "MOBILE_APP"] | None = None


class RefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)
    revoke_all: bool = True


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class ActivateAccountRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    password: str = Field(min_length=10, max_length=128)


class CompanySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    status: str


class ProfileSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    phone: str | None = None
    employee_code: str | None = None
    designation: str | None = None


class AuthenticatedUserResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    role: str
    status: str
    is_active: bool
    company: CompanySummary
    profile: ProfileSummary | None = None
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int
    user: AuthenticatedUserResponse


class MessageResponse(BaseModel):
    message: str


class ActivationResponse(BaseModel):
    message: str
    email: EmailStr
    role: str


class ActivationTokenValidateResponse(BaseModel):
    valid: bool
    email: EmailStr
    full_name: str
    company_name: str
    role: str
    expires_at: datetime


class ActivationTokenIssueResponse(BaseModel):
    employee_id: uuid.UUID
    email: EmailStr
    status: str
    activation_expires_at: datetime
    activation_token: str | None = Field(
        default=None,
        description=(
            "Single-use activation token returned in non-production "
            "environments for local onboarding link sharing; omitted in production."
        ),
    )


class EmployeeCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    employee_code: str | None = Field(default=None, max_length=64)
    designation: str | None = Field(default=None, max_length=100)
    role: Literal["ADMIN", "SALESPERSON"] = "SALESPERSON"


class EmployeeStatusUpdateRequest(BaseModel):
    status: Literal["ACTIVE", "DISABLED"]


class EmployeePhoneUpdateRequest(BaseModel):
    phone: str | None = Field(default=None, max_length=32)


class EmployeeItemResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    email: EmailStr
    role: str
    status: str
    is_active: bool
    full_name: str
    phone: str | None = None
    employee_code: str | None = None
    designation: str | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class EmployeeCreateResponse(EmployeeItemResponse):
    activation_expires_at: datetime
    activation_token: str | None = Field(
        default=None,
        description=(
            "One-time activation token returned in non-production environments "
            "for local onboarding workflows; omitted in production."
        ),
    )
