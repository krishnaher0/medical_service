"""
core/utils.py
Shared helpers: AES-256-GCM PHI encryption, pagination, date utilities,
MIME-type validation, and S3 upload helper.
"""
from __future__ import annotations

import logging
import mimetypes
import os
import secrets
from datetime import datetime, timezone
from math import ceil
from typing import Any, Dict, Generic, List, Optional, TypeVar
from uuid import UUID

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel

from core.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T")

# ── Pagination ─────────────────────────────────────────────────────────────────

class PaginationParams(BaseModel):
    page: int = 1
    page_size: int = 20

    @property
    def skip(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int

    @classmethod
    def build(
        cls,
        items: List[T],
        total: int,
        page: int,
        page_size: int,
    ) -> "PaginatedResponse[T]":
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=ceil(total / page_size) if page_size else 1,
        )


# ── Date utilities ─────────────────────────────────────────────────────────────

def utcnow() -> datetime:
    """Return current UTC datetime (timezone-aware)."""
    return datetime.now(tz=timezone.utc)


def utcnow_naive() -> datetime:
    """Return current UTC datetime without tzinfo (for MongoDB storage)."""
    return datetime.utcnow()


# ── AES-256-GCM PHI Field Encryption ──────────────────────────────────────────

class FieldEncryption:
    """
    AES-256-GCM symmetric encryption for PHI fields.

    Ciphertext format (all base64-encoded together as hex string):
        nonce (12 bytes) || ciphertext || tag (16 bytes)

    The nonce is randomly generated per encryption call.
    """

    _PREFIX = "enc:"  # Sentinel to detect already-encrypted values

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("AES-256 key must be exactly 32 bytes.")
        self._aesgcm = AESGCM(key)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string and return a hex-encoded ciphertext with nonce prefix."""
        if plaintext.startswith(self._PREFIX):
            return plaintext  # Already encrypted — idempotent
        nonce = secrets.token_bytes(12)
        ct = self._aesgcm.encrypt(nonce, plaintext.encode(), None)
        return self._PREFIX + (nonce + ct).hex()

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a hex-encoded ciphertext. Returns plaintext."""
        if not ciphertext.startswith(self._PREFIX):
            return ciphertext  # Not encrypted — return as-is
        raw = bytes.fromhex(ciphertext[len(self._PREFIX):])
        nonce, ct = raw[:12], raw[12:]
        return self._aesgcm.decrypt(nonce, ct, None).decode()

    def encrypt_optional(self, value: Optional[str]) -> Optional[str]:
        return self.encrypt(value) if value is not None else None

    def decrypt_optional(self, value: Optional[str]) -> Optional[str]:
        return self.decrypt(value) if value is not None else None


# Module-level singleton using the key from settings
_phi_encryption: Optional[FieldEncryption] = None


def get_phi_encryption() -> FieldEncryption:
    global _phi_encryption
    if _phi_encryption is None:
        _phi_encryption = FieldEncryption(settings.phi_key_bytes)
    return _phi_encryption


def encrypt_phi(value: str) -> str:
    return get_phi_encryption().encrypt(value)


def decrypt_phi(value: str) -> str:
    return get_phi_encryption().decrypt(value)


def encrypt_phi_optional(value: Optional[str]) -> Optional[str]:
    return get_phi_encryption().encrypt_optional(value)


def decrypt_phi_optional(value: Optional[str]) -> Optional[str]:
    return get_phi_encryption().decrypt_optional(value)


# ── MIME-type / file validation ────────────────────────────────────────────────

ALLOWED_IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff",
    "image/bmp",
}

ALLOWED_DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
}

MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_upload_mime(
    content: bytes,
    filename: str,
    allowed_types: set[str] | None = None,
) -> str:
    """
    Validate file MIME type by inspecting magic bytes and filename extension.
    Returns the detected MIME type string.
    Raises ValueError if the type is not allowed.
    """
    if allowed_types is None:
        allowed_types = ALLOWED_IMAGE_MIME_TYPES | ALLOWED_DOCUMENT_MIME_TYPES

    # Check by magic bytes (first 16 bytes)
    mime_by_magic = _detect_mime_by_magic(content[:16])
    # Fallback to extension
    mime_by_ext, _ = mimetypes.guess_type(filename)
    detected = mime_by_magic or mime_by_ext or "application/octet-stream"

    if detected not in allowed_types:
        raise ValueError(
            f"File type '{detected}' is not allowed. "
            f"Allowed: {', '.join(sorted(allowed_types))}"
        )
    return detected


def _detect_mime_by_magic(header: bytes) -> Optional[str]:
    """Detect MIME type from magic bytes."""
    if header[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if header[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if header[:4] == b"%PDF":
        return "application/pdf"
    if header[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    if header[:2] == b"BM":
        return "image/bmp"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    return None


# ── AWS S3 helpers ─────────────────────────────────────────────────────────────

def get_s3_client() -> Any:
    """Return a boto3 S3 client configured from settings."""
    kwargs: Dict[str, Any] = {
        "region_name": settings.AWS_REGION,
        "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
        "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY,
    }
    if settings.S3_ENDPOINT_URL:
        kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
    return boto3.client("s3", **kwargs)


async def upload_to_s3(
    content: bytes,
    key: str,
    content_type: str,
) -> str:
    """
    Upload bytes to S3 and return the object key.
    Runs synchronously in a thread pool via asyncio.to_thread.
    """
    import asyncio

    def _upload() -> str:
        client = get_s3_client()
        client.put_object(
            Bucket=settings.S3_BUCKET_NAME,
            Key=key,
            Body=content,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
        return key

    try:
        return await asyncio.to_thread(_upload)
    except (BotoCoreError, ClientError) as exc:
        logger.error("S3 upload failed for key '%s': %s", key, exc)
        raise


def generate_presigned_url(key: str, expiry: int | None = None) -> str:
    """Generate a pre-signed S3 GET URL."""
    client = get_s3_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.S3_BUCKET_NAME, "Key": key},
        ExpiresIn=expiry or settings.S3_PRESIGNED_URL_EXPIRY,
    )


# ── Misc helpers ───────────────────────────────────────────────────────────────

def build_s3_key(folder: str, user_id: UUID, filename: str) -> str:
    """Build a namespaced S3 object key."""
    ext = os.path.splitext(filename)[-1].lower()
    unique = secrets.token_hex(8)
    return f"{folder}/{user_id}/{unique}{ext}"
