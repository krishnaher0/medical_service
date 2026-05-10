"""
api/v1/auth.py
Authentication endpoints: register, login, OTP, refresh, logout, OAuth2.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.dependencies import get_current_user
from schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    OAuthCallbackRequest,
    OTPRequestSchema,
    OTPVerifyRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from services import auth_service
from services.notification_service import send_sms, send_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(body: RegisterRequest) -> UserResponse:
    """Register a new user account."""
    return await auth_service.register_user(
        full_name=body.full_name,
        password=body.password,
        role=body.role,
        email=str(body.email) if body.email else None,
        phone=body.phone,
    )


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request) -> TokenResponse:
    """Authenticate with email/phone + password."""
    return await auth_service.login_user(
        password=body.password,
        email=str(body.email) if body.email else None,
        phone=body.phone,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshTokenRequest, request: Request) -> TokenResponse:
    """Rotate refresh token and issue new token pair."""
    return await auth_service.refresh_tokens(
        refresh_token=body.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(body: LogoutRequest) -> MessageResponse:
    """Revoke a refresh token (logout)."""
    await auth_service.logout(body.refresh_token)
    return MessageResponse(message="Logged out successfully.")


@router.post("/otp/send", response_model=MessageResponse)
async def send_otp(body: OTPRequestSchema) -> MessageResponse:
    """Send a 6-digit OTP to phone or email."""
    otp = await auth_service.send_otp(target=body.target, purpose=body.purpose)

    # Deliver OTP via appropriate channel
    if "@" in body.target:
        await send_email(
            to=body.target,
            subject="Your verification code",
            body=f"Your OTP is: {otp}. Valid for {5} minutes.",
        )
    else:
        await send_sms(to=body.target, body=f"Your MedicalApp OTP: {otp}")

    return MessageResponse(message="OTP sent successfully.")


@router.post("/otp/verify", response_model=MessageResponse)
async def verify_otp(body: OTPVerifyRequest) -> MessageResponse:
    """Verify an OTP code."""
    await auth_service.verify_otp_code(
        target=body.target, otp=body.otp, purpose=body.purpose
    )
    return MessageResponse(message="OTP verified successfully.")


@router.post("/verify/phone", response_model=UserResponse)
async def verify_phone(
    body: OTPVerifyRequest,
    current_user=Depends(get_current_user),
) -> UserResponse:
    """Verify phone number with OTP."""
    return await auth_service.verify_phone(
        user_id=current_user.id, phone=body.target, otp=body.otp
    )


@router.post("/verify/email", response_model=UserResponse)
async def verify_email(
    body: OTPVerifyRequest,
    current_user=Depends(get_current_user),
) -> UserResponse:
    """Verify email address with OTP."""
    return await auth_service.verify_email(
        user_id=current_user.id, email=body.target, otp=body.otp
    )


@router.post("/password/reset", response_model=MessageResponse)
async def reset_password(body: PasswordResetRequest) -> MessageResponse:
    """Reset password using OTP verification."""
    await auth_service.reset_password(
        target=body.target, otp=body.otp, new_password=body.new_password
    )
    return MessageResponse(message="Password reset successfully.")


@router.post("/password/change", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    current_user=Depends(get_current_user),
) -> MessageResponse:
    """Change password for authenticated user."""
    from core.security import verify_password, hash_password
    from core.exceptions import UnauthorizedError

    if not current_user.hashed_password or not verify_password(
        body.current_password, current_user.hashed_password
    ):
        raise UnauthorizedError("Current password is incorrect.")

    current_user.hashed_password = hash_password(body.new_password)
    await current_user.save()
    return MessageResponse(message="Password changed successfully.")


@router.post("/oauth/callback", response_model=TokenResponse)
async def oauth_callback(body: OAuthCallbackRequest) -> TokenResponse:
    """Handle OAuth2 callback (Google / Apple Sign-In)."""
    return await auth_service.oauth_login(
        provider=body.provider, id_token=body.id_token
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user=Depends(get_current_user)) -> UserResponse:
    """Return the currently authenticated user's profile."""
    from services.auth_service import _to_user_response
    return _to_user_response(current_user)
