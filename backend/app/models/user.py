"""Pydantic models for users, roles, and authentication."""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class UserRole(str, Enum):
    HOD = "hod"
    STUDENT = "student"
    FACULTY = "faculty"  # Reserved for future versions; not granted HOD access
    ADMIN = "admin"


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: UserRole
    branch: Optional[str] = None
    is_active: bool = True
    created_at: datetime


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class StudentEmailValidationRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)


class StudentEmailValidationResponse(BaseModel):
    valid_format: bool
    roll_number: Optional[str] = None
    domain_allowed: bool
    registered: bool
    message: str
    email_provider_configured: bool


class StudentOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)


class StudentOtpRequestResponse(BaseModel):
    sent: bool
    provider: str
    roll_number: str
    expires_in_seconds: int
    message: str
    dev_otp_preview: Optional[str] = None


class StudentOtpVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    otp: str = Field(..., min_length=6, max_length=6)
