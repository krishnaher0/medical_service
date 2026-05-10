from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class Medicine(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    name: str
    generic_name: Optional[str] = None
    brand_names: List[str] = Field(default_factory=list)
    drug_class: Optional[str] = None
    dosage_forms: List[str] = Field(default_factory=list)
    strength: Optional[str] = None
    manufacturer: Optional[str] = None
    openfda_data: Dict = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    contraindications: List[str] = Field(default_factory=list)
    side_effects: List[str] = Field(default_factory=list)
    is_verified: bool = False
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "medicines"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("name", ASCENDING)]),
            IndexModel([("generic_name", ASCENDING)]),
            IndexModel([("name", "text"), ("generic_name", "text"), ("brand_names", "text")]),
        ]


class MedicineScan(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    task_id: str
    s3_key: str
    status: Literal["pending", "processing", "completed", "failed"] = "pending"
    medicine_name: Optional[str] = None
    verified: bool = False
    confidence: Optional[float] = None
    expiry_date: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    openfda_data: Dict = Field(default_factory=dict)
    matched_medicine_id: Optional[UUID] = None
    error_message: Optional[str] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "medicine_scans"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("task_id", ASCENDING)], unique=True),
            IndexModel([("status", ASCENDING)]),
        ]


class DoseLog(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    medicine_id: UUID
    reminder_id: Optional[UUID] = None
    scheduled_at: datetime
    taken_at: Optional[datetime] = None
    status: Literal["taken", "missed", "skipped"] = "missed"
    notes: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "dose_logs"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("medicine_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("scheduled_at", DESCENDING)]),
            IndexModel([("status", ASCENDING)]),
        ]


class Reminder(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    medicine_id: UUID
    medicine_name: str
    dose_amount: str
    frequency: Literal["once_daily", "twice_daily", "three_times_daily", "every_x_hours", "as_needed"]
    times_of_day: List[str] = Field(default_factory=list)
    start_date: datetime
    end_date: Optional[datetime] = None
    is_active: bool = True
    next_due_at: Optional[datetime] = None
    notes: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "reminders"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("is_active", ASCENDING)]),
            IndexModel([("next_due_at", ASCENDING)]),
            IndexModel([("medicine_id", ASCENDING)]),
        ]
