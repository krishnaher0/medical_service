"""
core/config.py
Centralised application configuration via pydantic-settings.
All values are loaded from environment variables / .env file.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import List, Literal

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────────────
    APP_ENV: Literal["development", "staging", "production"] = "development"
    APP_NAME: str = "MedicalApp"
    APP_BASE_URL: AnyHttpUrl = "http://localhost:8000"  # type: ignore[assignment]
    APP_SECRET_KEY: str = Field(..., min_length=32)
    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, v: str | List[str]) -> List[str]:
        if isinstance(v, str):
            # Handle JSON array string: '["a","b"]'
            stripped = v.strip()
            if stripped.startswith("["):
                import json
                return json.loads(stripped)
            # Handle comma-separated: "a,b,c"
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return v

    # ── JWT ────────────────────────────────────────────────────────────────────
    JWT_PRIVATE_KEY: str = Field(..., description="RSA private key PEM for RS256 signing")
    JWT_PUBLIC_KEY: str = Field(..., description="RSA public key PEM for RS256 verification")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # ── MongoDB ────────────────────────────────────────────────────────────────
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "medical_app"

    # ── Redis ──────────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── Celery ─────────────────────────────────────────────────────────────────
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # ── PHI Encryption (AES-256-GCM) ──────────────────────────────────────────
    PHI_ENCRYPTION_KEY: str = Field(
        ...,
        min_length=64,
        max_length=64,
        description="64 hex chars = 32 bytes AES-256 key",
    )

    # ── AWS S3 ─────────────────────────────────────────────────────────────────
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: str = "medical-app-uploads"
    S3_ENDPOINT_URL: str | None = None
    S3_PRESIGNED_URL_EXPIRY: int = 3600

    # ── Twilio ─────────────────────────────────────────────────────────────────
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""

    # ── Firebase ───────────────────────────────────────────────────────────────
    FIREBASE_CREDENTIALS_PATH: str = "/run/secrets/firebase_credentials.json"

    # ── OpenAI ─────────────────────────────────────────────────────────────────
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_MAX_TOKENS: int = 1024

    # ── OpenFDA ────────────────────────────────────────────────────────────────
    OPENFDA_API_KEY: str = ""
    OPENFDA_BASE_URL: str = "https://api.fda.gov/drug/label.json"

    # ── Google OAuth ───────────────────────────────────────────────────────────
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    # ── Rate Limiting ──────────────────────────────────────────────────────────
    OTP_RATE_LIMIT_PER_HOUR: int = 3
    OTP_TTL_MINUTES: int = 5

    # ── Logging ────────────────────────────────────────────────────────────────
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["json", "console"] = "console"

    # ── Derived helpers ────────────────────────────────────────────────────────
    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def jwt_private_key_bytes(self) -> str:
        """Normalise escaped newlines from env var."""
        return self.JWT_PRIVATE_KEY.replace("\\n", "\n")

    @property
    def jwt_public_key_bytes(self) -> str:
        return self.JWT_PUBLIC_KEY.replace("\\n", "\n")

    @property
    def phi_key_bytes(self) -> bytes:
        """Return raw 32-byte AES key from hex string."""
        return bytes.fromhex(self.PHI_ENCRYPTION_KEY)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance."""
    return Settings()  # type: ignore[call-arg]


# Module-level convenience alias
settings: Settings = get_settings()


def configure_logging() -> None:
    """Configure root logger based on settings."""
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    # Silence noisy third-party loggers in production
    if settings.is_production:
        logging.getLogger("motor").setLevel(logging.WARNING)
        logging.getLogger("pymongo").setLevel(logging.WARNING)
        logging.getLogger("httpx").setLevel(logging.WARNING)
