from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

BLOOD_GROUPS = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


class BloodBank(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    name: str
    address: str
    phone: str
    email: Optional[str] = None
    license_number: Optional[str] = None
    is_active: bool = True
    location: Dict
    operating_hours: Optional[str] = None
    accepts_walk_in: bool = True
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "blood_banks"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("location", "2dsphere")]),
            IndexModel([("is_active", ASCENDING)]),
        ]


class BloodInventory(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    blood_bank_id: UUID
    blood_group: BLOOD_GROUPS
    units_available: int = 0
    units_reserved: int = 0
    last_updated: datetime = Field(default_factory=datetime.utcnow)

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()
        self.last_updated = datetime.utcnow()

    class Settings:
        name = "blood_inventory"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("blood_bank_id", ASCENDING), ("blood_group", ASCENDING)], unique=True),
            IndexModel([("blood_group", ASCENDING)]),
        ]


class BloodRequest(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    requester_user_id: UUID
    patient_name: Optional[str] = None
    blood_group: BLOOD_GROUPS
    units_needed: int = 1
    urgency: Literal["routine", "urgent", "emergency"] = "routine"
    hospital_name: Optional[str] = None
    hospital_location: Optional[Dict] = None
    notes: Optional[str] = None
    status: Literal["open", "partially_fulfilled", "fulfilled", "cancelled"] = "open"
    fulfilled_by_bank_id: Optional[UUID] = None
    fulfilled_at: Optional[datetime] = None
    notified_donor_ids: List[UUID] = Field(default_factory=list)
    accepted_donor_id: Optional[UUID] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "blood_requests"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("requester_user_id", ASCENDING)]),
            IndexModel([("blood_group", ASCENDING)]),
            IndexModel([("status", ASCENDING)]),
            IndexModel([("hospital_location", "2dsphere")], sparse=True),
            IndexModel([("created_at", DESCENDING)]),
        ]


class DonorProfile(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    blood_group: BLOOD_GROUPS
    is_available_to_donate: bool = True
    last_donation_date: Optional[datetime] = None
    total_donations: int = 0
    location: Optional[Dict] = None
    notification_radius_km: float = 25.0
    medical_conditions: List[str] = Field(default_factory=list)
    is_eligible: bool = True
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "donor_profiles"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)], unique=True),
            IndexModel([("blood_group", ASCENDING)]),
            IndexModel([("is_available_to_donate", ASCENDING)]),
            IndexModel([("location", "2dsphere")], sparse=True),
        ]
