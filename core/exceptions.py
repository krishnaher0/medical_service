"""
core/exceptions.py
Custom HTTPException subclasses for consistent error responses.
"""
from __future__ import annotations

from fastapi import HTTPException, status


class BadRequestError(HTTPException):
    def __init__(self, detail: str = "Bad request."):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


class UnauthorizedError(HTTPException):
    def __init__(self, detail: str = "Authentication required."):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenError(HTTPException):
    def __init__(self, detail: str = "You do not have permission to perform this action."):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


class NotFoundError(HTTPException):
    def __init__(self, resource: str = "Resource"):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{resource} not found.",
        )


class ConflictError(HTTPException):
    def __init__(self, detail: str = "Resource already exists."):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


class UnprocessableError(HTTPException):
    def __init__(self, detail: str = "Unprocessable entity."):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail
        )


class RateLimitError(HTTPException):
    def __init__(self, detail: str = "Too many requests. Please try again later."):
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail
        )


class ServiceUnavailableError(HTTPException):
    def __init__(self, detail: str = "Service temporarily unavailable."):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail
        )


class TokenExpiredError(UnauthorizedError):
    def __init__(self) -> None:
        super().__init__(detail="Token has expired.")


class InvalidTokenError(UnauthorizedError):
    def __init__(self) -> None:
        super().__init__(detail="Invalid or malformed token.")


class AccountSuspendedError(ForbiddenError):
    def __init__(self) -> None:
        super().__init__(detail="Your account has been suspended.")


class OTPExpiredError(BadRequestError):
    def __init__(self) -> None:
        super().__init__(detail="OTP has expired. Please request a new one.")


class OTPInvalidError(BadRequestError):
    def __init__(self) -> None:
        super().__init__(detail="Invalid OTP.")


class FileTooLargeError(BadRequestError):
    def __init__(self, max_mb: int = 10) -> None:
        super().__init__(detail=f"File exceeds maximum allowed size of {max_mb} MB.")


class InvalidFileTypeError(BadRequestError):
    def __init__(self, allowed: list[str] | None = None) -> None:
        allowed_str = ", ".join(allowed) if allowed else "allowed types"
        super().__init__(detail=f"Invalid file type. Allowed: {allowed_str}.")
