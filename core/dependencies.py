"""
core/dependencies.py
FastAPI dependency functions for authentication and role-based access control.
"""
from __future__ import annotations

import logging
from typing import Callable
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from core.exceptions import (
    AccountSuspendedError,
    ForbiddenError,
    InvalidTokenError,
    TokenExpiredError,
)
from core.security import decode_access_token

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> "User":  # type: ignore[name-defined]  # noqa: F821
    """
    FastAPI dependency: decode JWT → fetch user from DB → check is_suspended.

    Returns the authenticated User document.
    Raises UnauthorizedError / AccountSuspendedError on failure.
    """
    from models.user import User  # local import to avoid circular deps

    if credentials is None:
        raise InvalidTokenError()

    token = credentials.credentials
    try:
        payload = decode_access_token(token)
    except JWTError as exc:
        logger.debug("JWT decode failed: %s", exc)
        if "expired" in str(exc).lower():
            raise TokenExpiredError()
        raise InvalidTokenError()

    user_id_str: str | None = payload.get("sub")
    if not user_id_str:
        raise InvalidTokenError()

    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise InvalidTokenError()

    user = await User.find_one(User.id == user_id, User.is_deleted == False)  # noqa: E712
    if user is None:
        raise InvalidTokenError()

    if user.is_suspended:
        raise AccountSuspendedError()

    return user


def require_role(*roles: str) -> Callable:
    """
    FastAPI dependency factory: wraps get_current_user and enforces role check.

    Usage:
        @router.get("/admin-only")
        async def handler(user = Depends(require_role("admin"))):
            ...
    """
    async def _check_role(
        current_user: "User" = Depends(get_current_user),  # noqa: F821
    ) -> "User":  # noqa: F821
        if current_user.role not in roles:
            raise ForbiddenError(
                detail=f"Required role(s): {', '.join(roles)}. "
                       f"Your role: {current_user.role}."
            )
        return current_user

    return _check_role
