"""
core/security.py
RS256 JWT creation / verification + bcrypt password hashing.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

from core.config import settings

logger = logging.getLogger(__name__)

# ── Password hashing ───────────────────────────────────────────────────────────
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


def hash_password(plain: str) -> str:
    """Hash a plain-text password with bcrypt (rounds=12)."""
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain-text password against a bcrypt hash."""
    return _pwd_context.verify(plain, hashed)


# ── OTP helpers ────────────────────────────────────────────────────────────────

def generate_otp() -> str:
    """Generate a cryptographically secure 6-digit OTP string."""
    return str(secrets.randbelow(900_000) + 100_000)


def hash_otp(otp: str) -> str:
    """Hash an OTP with bcrypt before storing in MongoDB."""
    return _pwd_context.hash(otp)


def verify_otp(plain: str, hashed: str) -> bool:
    """Verify a plain OTP against its bcrypt hash."""
    return _pwd_context.verify(plain, hashed)


# ── Refresh token helpers ──────────────────────────────────────────────────────

def generate_refresh_token() -> str:
    """Generate a cryptographically secure random refresh token (URL-safe)."""
    return secrets.token_urlsafe(64)


def hash_refresh_token(token: str) -> str:
    """SHA-256 hash of a refresh token for safe storage in MongoDB."""
    return hashlib.sha256(token.encode()).hexdigest()


# ── JWT (RS256) ────────────────────────────────────────────────────────────────

ALGORITHM = "RS256"


def create_access_token(
    subject: str | UUID,
    role: str,
    extra_claims: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Create a signed RS256 JWT access token.

    Args:
        subject:      User ID (UUID or str).
        role:         User role string (e.g. "patient", "admin").
        extra_claims: Optional additional claims to embed.

    Returns:
        Signed JWT string.
    """
    now = datetime.now(tz=timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: Dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(
        payload,
        settings.jwt_private_key_bytes,
        algorithm=ALGORITHM,
    )


def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Decode and verify an RS256 JWT access token.

    Raises:
        JWTError: If the token is invalid, expired, or tampered.
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_public_key_bytes,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
        if payload.get("type") != "access":
            raise JWTError("Token type mismatch — expected 'access'.")
        return payload
    except JWTError:
        raise
    except Exception as exc:
        raise JWTError(f"Token decode failed: {exc}") from exc
