"""
services/auth_service.py
Business logic for registration, login, OTP, token rotation, OAuth2.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from uuid import UUID, uuid4

from jose import JWTError

from core.config import settings
from core.exceptions import (
    BadRequestError,
    ConflictError,
    InvalidTokenError,
    NotFoundError,
    OTPExpiredError,
    OTPInvalidError,
    RateLimitError,
    UnauthorizedError,
)
from core.redis import get_redis_pool, redis_incr_with_ttl
from core.security import (
    create_access_token,
    generate_otp,
    generate_refresh_token,
    hash_otp,
    hash_password,
    hash_refresh_token,
    verify_otp,
    verify_password,
)
from core.utils import decrypt_phi, encrypt_phi
from models.user import OTPCode, User, UserSession
from schemas.auth import TokenResponse, UserResponse

logger = logging.getLogger(__name__)


# ── Registration ───────────────────────────────────────────────────────────────

async def register_user(
    full_name: str,
    password: str,
    role: str,
    email: Optional[str] = None,
    phone: Optional[str] = None,
) -> UserResponse:
    """Register a new user. Stores fields as plain text for simplicity."""
    if email:
        existing = await User.find_one(User.email == email, User.is_deleted == False)  # noqa: E712
        if existing:
            raise ConflictError("An account with this email already exists.")

    if phone:
        existing = await User.find_one(User.phone == phone, User.is_deleted == False)  # noqa: E712
        if existing:
            raise ConflictError("An account with this phone number already exists.")

    user = User(
        full_name=full_name,
        email=email,
        phone=phone,
        hashed_password=hash_password(password),
        role=role,  # type: ignore[arg-type]
    )
    await user.insert()
    logger.info("New user registered: %s (role=%s)", user.id, role)
    return _to_user_response(user)


# ── Login ──────────────────────────────────────────────────────────────────────

async def login_user(
    password: str,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> TokenResponse:
    """
    Authenticate user with email/phone + password.
    Returns access + refresh token pair.
    """
    user = await _find_user_by_contact(email=email, phone=phone)
    if user is None or not user.hashed_password:
        raise UnauthorizedError("Invalid credentials.")

    if not verify_password(password, user.hashed_password):
        raise UnauthorizedError("Invalid credentials.")

    if user.is_suspended:
        raise UnauthorizedError("Account suspended.")

    return await _issue_token_pair(user, user_agent=user_agent, ip_address=ip_address)


# ── Token Rotation ─────────────────────────────────────────────────────────────

async def refresh_tokens(
    refresh_token: str,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> TokenResponse:
    """
    Rotate refresh token. Implements token family rotation:
    if an old (already-used) token is presented, revoke the entire family.
    """
    hashed = hash_refresh_token(refresh_token)
    session = await UserSession.find_one(UserSession.hashed_token == hashed)

    if session is None:
        # Token not found — could be a replay attack; revoke family if we can identify it
        logger.warning("Unknown refresh token presented — possible replay attack.")
        raise InvalidTokenError()

    if session.is_revoked:
        # Token reuse detected — revoke entire family
        logger.warning(
            "Refresh token reuse detected for family %s — revoking all sessions.",
            session.family_id,
        )
        await UserSession.find(
            UserSession.family_id == session.family_id
        ).update({"$set": {"is_revoked": True}})
        raise InvalidTokenError()

    if session.expires_at < datetime.utcnow():
        raise InvalidTokenError()

    # Revoke current token
    session.is_revoked = True
    await session.save()

    user = await User.find_one(User.id == session.user_id, User.is_deleted == False)  # noqa: E712
    if user is None or user.is_suspended:
        raise InvalidTokenError()

    # Issue new token pair in the same family
    return await _issue_token_pair(
        user,
        family_id=session.family_id,
        user_agent=user_agent,
        ip_address=ip_address,
    )


async def logout(refresh_token: str) -> None:
    """Revoke a specific refresh token."""
    hashed = hash_refresh_token(refresh_token)
    session = await UserSession.find_one(UserSession.hashed_token == hashed)
    if session:
        session.is_revoked = True
        await session.save()


# ── OTP ────────────────────────────────────────────────────────────────────────

async def send_otp(target: str, purpose: str) -> str:
    """
    Generate and store an OTP. Enforces rate limiting via Redis.
    Returns the plain OTP (caller sends it via SMS/email).
    """
    rate_key = f"otp_rate:{purpose}:{target}"
    count = await redis_incr_with_ttl(rate_key, ttl_seconds=3600)
    if count > settings.OTP_RATE_LIMIT_PER_HOUR:
        raise RateLimitError(
            f"OTP limit reached. Max {settings.OTP_RATE_LIMIT_PER_HOUR} per hour."
        )

    otp = generate_otp()
    expires_at = datetime.utcnow() + timedelta(minutes=settings.OTP_TTL_MINUTES)

    # Invalidate any existing unused OTPs for this target+purpose
    await OTPCode.find(
        OTPCode.target == target,
        OTPCode.purpose == purpose,  # type: ignore[arg-type]
        OTPCode.is_used == False,  # noqa: E712
    ).update({"$set": {"is_used": True}})

    otp_doc = OTPCode(
        target=target,
        purpose=purpose,  # type: ignore[arg-type]
        hashed_otp=hash_otp(otp),
        expires_at=expires_at,
    )
    await otp_doc.insert()
    logger.info("OTP issued for target=%s purpose=%s", target, purpose)
    return otp


async def verify_otp_code(target: str, otp: str, purpose: str) -> bool:
    """
    Verify an OTP. Marks it as used on success.
    Raises OTPExpiredError / OTPInvalidError on failure.
    """
    record = await OTPCode.find_one(
        OTPCode.target == target,
        OTPCode.purpose == purpose,  # type: ignore[arg-type]
        OTPCode.is_used == False,  # noqa: E712
    )
    if record is None:
        raise OTPInvalidError()

    if record.expires_at < datetime.utcnow():
        raise OTPExpiredError()

    if not verify_otp(otp, record.hashed_otp):
        raise OTPInvalidError()

    record.is_used = True
    await record.save()
    return True


async def verify_phone(user_id: UUID, phone: str, otp: str) -> UserResponse:
    """Verify phone OTP and mark user phone as verified."""
    await verify_otp_code(phone, otp, "phone_verify")
    user = await User.find_one(User.id == user_id)
    if not user:
        raise NotFoundError("User")
    user.is_phone_verified = True
    await user.save()
    return _to_user_response(user)


async def verify_email(user_id: UUID, email: str, otp: str) -> UserResponse:
    """Verify email OTP and mark user email as verified."""
    await verify_otp_code(email, otp, "email_verify")
    user = await User.find_one(User.id == user_id)
    if not user:
        raise NotFoundError("User")
    user.is_email_verified = True
    await user.save()
    return _to_user_response(user)


async def reset_password(target: str, otp: str, new_password: str) -> None:
    """Reset password after OTP verification."""
    await verify_otp_code(target, otp, "password_reset")
    user = await _find_user_by_contact(
        email=target if "@" in target else None,
        phone=target if "@" not in target else None,
    )
    if not user:
        raise NotFoundError("User")
    user.hashed_password = hash_password(new_password)
    await user.save()
    # Revoke all sessions
    await UserSession.find(UserSession.user_id == user.id).update(
        {"$set": {"is_revoked": True}}
    )
    logger.info("Password reset for user %s", user.id)


# ── OAuth2 ─────────────────────────────────────────────────────────────────────

async def oauth_login(provider: str, id_token: str) -> TokenResponse:
    """
    Validate an OAuth2 id_token (Google/Apple) and return token pair.
    Creates user account if first login.
    """
    from models.user import OAuthAccount

    provider_user_id, email, name = await _verify_oauth_token(provider, id_token)

    # Find existing OAuth account
    oauth_account = await OAuthAccount.find_one(
        OAuthAccount.provider == provider,
        OAuthAccount.provider_user_id == provider_user_id,
    )

    if oauth_account:
        user = await User.find_one(User.id == oauth_account.user_id)
        if not user or user.is_suspended:
            raise UnauthorizedError("Account not accessible.")
    else:
        # Create new user
        user = await User.find_one(User.email == email) if email else None
        if not user:
            user = User(
                full_name=name or "OAuth User",
                email=email,
                is_email_verified=True,
            )
            await user.insert()

        oauth_account = OAuthAccount(
            user_id=user.id,
            provider=provider,
            provider_user_id=provider_user_id,
        )
        await oauth_account.insert()

    return await _issue_token_pair(user)


async def _verify_oauth_token(
    provider: str, id_token: str
) -> tuple:
    """Verify OAuth id_token and return (provider_user_id, email, name)."""

    # ── DEV MOCK: accept token in format "mock:{email}:{name}" ────────────────
    if id_token.startswith("mock:") and settings.APP_ENV == "development":
        parts = id_token.split(":")
        mock_email = parts[1] if len(parts) > 1 else "mockuser@example.com"
        mock_name = parts[2] if len(parts) > 2 else "Mock User"
        mock_id = f"mock_{mock_email.replace('@', '_').replace('.', '_')}"
        logger.warning("DEV MOCK OAuth used for email=%s", mock_email)
        return mock_id, mock_email, mock_name
    # ─────────────────────────────────────────────────────────────────────────

    if provider == "google":
        try:
            from google.oauth2 import id_token as google_id_token  # type: ignore
            from google.auth.transport import requests as google_requests  # type: ignore
            idinfo = google_id_token.verify_oauth2_token(
                id_token,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID,  # validates audience
            )
            return idinfo["sub"], idinfo.get("email"), idinfo.get("name")
        except Exception as exc:
            logger.warning("Google token verification failed: %s", exc)
            raise UnauthorizedError("Invalid Google token.")

    raise BadRequestError(f"Unsupported OAuth provider: {provider}")


# ── Internal helpers ───────────────────────────────────────────────────────────

async def _find_user_by_contact(
    email: Optional[str] = None,
    phone: Optional[str] = None,
) -> Optional[User]:
    if email:
        return await User.find_one(User.email == email, User.is_deleted == False)  # noqa: E712
    if phone:
        return await User.find_one(User.phone == phone, User.is_deleted == False)  # noqa: E712
    return None


async def _issue_token_pair(
    user: User,
    family_id: Optional[UUID] = None,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> TokenResponse:
    """Create access + refresh token and persist session."""
    access_token = create_access_token(subject=user.id, role=user.role)
    raw_refresh = generate_refresh_token()
    hashed_refresh = hash_refresh_token(raw_refresh)

    expires_at = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    session = UserSession(
        user_id=user.id,
        hashed_token=hashed_refresh,
        family_id=family_id or uuid4(),
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    await session.insert()

    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def _to_user_response(user: User) -> UserResponse:
    """Map a User document to UserResponse."""
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=user.role,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        is_phone_verified=user.is_phone_verified,
    )
