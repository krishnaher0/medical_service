"""
models/user.py
User, UserSession, OAuthAccount, OTPCode, ConsentLog — Beanie Documents.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID, uuid4

from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, IndexModel


class User(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    address: Optional[str] = None
    blood_group: Optional[str] = None

    hashed_password: Optional[str] = None
    role: Literal["patient", "doctor", "admin", "ambulance_driver", "blood_bank_staff"] = "patient"
    is_active: bool = True
    is_suspended: bool = False
    is_email_verified: bool = False
    is_phone_verified: bool = False
    profile_picture_key: Optional[str] = None
    fcm_token: Optional[str] = None
    preferred_language: str = "en"
    timezone: str = "UTC"

    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "users"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("email", ASCENDING)], unique=True, sparse=True),
            IndexModel([("role", ASCENDING)]),
            IndexModel([("is_deleted", ASCENDING)]),
        ]


class UserSession(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    user_id: UUID
    hashed_token: str
    family_id: UUID = Field(default_factory=uuid4)
    is_revoked: bool = False
    expires_at: datetime
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "user_sessions"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("hashed_token", ASCENDING)], unique=True),
            IndexModel([("family_id", ASCENDING)]),
            IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0),
        ]


class OAuthAccount(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    user_id: UUID
    provider: str
    provider_user_id: str
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_expires_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "oauth_accounts"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("provider", ASCENDING), ("provider_user_id", ASCENDING)], unique=True),
        ]


class OTPCode(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    user_id: Optional[UUID] = None
    target: str
    purpose: Literal["phone_verify", "email_verify", "login", "password_reset"]
    hashed_otp: str
    is_used: bool = False
    expires_at: datetime

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "otp_codes"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("target", ASCENDING), ("purpose", ASCENDING)]),
            IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0),
        ]


class ConsentLog(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    user_id: UUID
    consent_type: str
    version: str
    granted: bool
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "consent_logs"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("consent_type", ASCENDING)]),
        ]
