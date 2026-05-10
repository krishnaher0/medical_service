from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class DiseaseEpisode(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    disease_name: str
    icd10_code: Optional[str] = None
    symptoms: List[str] = Field(default_factory=list)
    onset_date: datetime
    recovery_date: Optional[datetime] = None
    severity: Optional[Literal["mild", "moderate", "severe", "critical"]] = None
    treatment_notes: Optional[str] = None
    hospitalized: bool = False
    linked_medicine_ids: List[UUID] = Field(default_factory=list)
    month_of_year: int = 0
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()
        if self.onset_date:
            self.month_of_year = self.onset_date.month

    class Settings:
        name = "disease_episodes"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("onset_date", DESCENDING)]),
            IndexModel([("month_of_year", ASCENDING)]),
        ]


class ActivityLog(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    activity_type: str
    duration_minutes: float
    calories_burned: Optional[float] = None
    distance_km: Optional[float] = None
    steps: Optional[int] = None
    heart_rate_avg: Optional[float] = None
    recorded_at: datetime
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "activity_logs"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("recorded_at", DESCENDING)]),
        ]


class DonationRecord(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    donation_type: Literal["whole_blood", "plasma", "platelets", "organ"]
    donated_at: datetime
    blood_bank_id: Optional[UUID] = None
    volume_ml: Optional[float] = None
    notes: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "donation_records"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("donated_at", DESCENDING)]),
        ]


class HealthInsight(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    insight_type: Literal["seasonal_risk", "adherence_relapse", "vital_anomaly", "general"]
    title: str
    body: str
    confidence: float
    supporting_data: dict = Field(default_factory=dict)
    is_read: bool = False
    expires_at: Optional[datetime] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "health_insights"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)]),
            IndexModel([("insight_type", ASCENDING)]),
        ]
