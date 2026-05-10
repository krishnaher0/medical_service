"""
schemas/auth.py
Pydantic v2 request/response schemas for authentication endpoints.
"""
from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{7,14}$")
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["patient", "doctor", "ambulance_driver", "blood_bank_staff"] = "patient"

    @field_validator("email", "phone")
    @classmethod
    def at_least_one_contact(cls, v: Optional[str], info: object) -> Optional[str]:
        return v

    def model_post_init(self, __context: object) -> None:
        if not self.email and not self.phone:
            raise ValueError("At least one of email or phone is required.")


class LoginRequest(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    password: str = Field(..., min_length=1)

    def model_post_init(self, __context: object) -> None:
        if not self.email and not self.phone:
            raise ValueError("Provide email or phone to login.")


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class OTPRequestSchema(BaseModel):
    target: str  # phone or email
    purpose: Literal["phone_verify", "email_verify", "login", "password_reset"]


class OTPVerifyRequest(BaseModel):
    target: str
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: Literal["phone_verify", "email_verify", "login", "password_reset"]


class PasswordResetRequest(BaseModel):
    target: str
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: UUID
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    role: str
    is_active: bool
    is_email_verified: bool
    is_phone_verified: bool
    profile_picture_url: Optional[str] = None

    model_config = {"from_attributes": True}


class OAuthCallbackRequest(BaseModel):
    provider: Literal["google", "apple"]
    id_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class MessageResponse(BaseModel):
    message: str
