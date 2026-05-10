from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class Ambulance(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    registration_number: str
    driver_user_id: UUID
    vehicle_type: Literal["basic", "advanced", "neonatal", "air"] = "basic"
    hospital_id: Optional[UUID] = None
    hospital_name: Optional[str] = None
    is_available: bool = True
    is_active: bool = True
    equipment: List[str] = Field(default_factory=list)
    location: Optional[Dict] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "ambulances"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("driver_user_id", ASCENDING)]),
            IndexModel([("is_available", ASCENDING)]),
            IndexModel([("location", "2dsphere")]),
            IndexModel([("registration_number", ASCENDING)], unique=True),
        ]


class AmbulanceLocation(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    ambulance_id: UUID
    booking_id: Optional[UUID] = None
    location: Dict
    speed_kmh: Optional[float] = None
    heading_degrees: Optional[float] = None
    recorded_at: datetime = Field(default_factory=datetime.utcnow)

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "ambulance_locations"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("ambulance_id", ASCENDING), ("recorded_at", DESCENDING)]),
            IndexModel([("booking_id", ASCENDING)]),
            IndexModel([("location", "2dsphere")]),
            IndexModel([("recorded_at", ASCENDING)], expireAfterSeconds=604_800),
        ]


class EmergencyRequest(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    patient_user_id: UUID
    ambulance_id: Optional[UUID] = None
    driver_user_id: Optional[UUID] = None
    pickup_location: Dict
    destination_location: Optional[Dict] = None
    pickup_address: Optional[str] = None
    destination_address: Optional[str] = None
    status: Literal["pending", "accepted", "en_route", "arrived", "completed", "cancelled"] = "pending"
    emergency_type: Optional[str] = None
    notes: Optional[str] = None
    requested_at: datetime = Field(default_factory=datetime.utcnow)
    accepted_at: Optional[datetime] = None
    arrived_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    estimated_arrival_minutes: Optional[float] = None
    distance_km: Optional[float] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "emergency_requests"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("patient_user_id", ASCENDING)]),
            IndexModel([("ambulance_id", ASCENDING)]),
            IndexModel([("status", ASCENDING)]),
            IndexModel([("pickup_location", "2dsphere")]),
            IndexModel([("requested_at", DESCENDING)]),
        ]
