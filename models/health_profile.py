from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class HealthProfile(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    bmi: Optional[float] = None
    gender: Optional[Literal["male", "female", "other", "prefer_not_to_say"]] = None
    smoking_status: Optional[Literal["never", "former", "current"]] = None
    alcohol_use: Optional[Literal["none", "occasional", "moderate", "heavy"]] = None
    exercise_frequency: Optional[Literal["sedentary", "light", "moderate", "active", "very_active"]] = None
    dietary_preference: Optional[str] = None
    allergies: List[str] = Field(default_factory=list)
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    fhir_patient_id: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "health_profiles"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [IndexModel([("user_id", ASCENDING)], unique=True)]


class HealthCondition(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    condition_name: str
    icd10_code: Optional[str] = None
    severity: Optional[Literal["mild", "moderate", "severe"]] = None
    diagnosed_at: Optional[datetime] = None
    is_active: bool = True
    notes: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "health_conditions"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("condition_name", ASCENDING)]),
            IndexModel([("is_active", ASCENDING)]),
        ]


class VitalLog(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    vital_type: Literal[
        "blood_pressure_systolic", "blood_pressure_diastolic", "heart_rate",
        "blood_glucose", "oxygen_saturation", "temperature", "weight",
        "respiratory_rate", "cholesterol_total", "cholesterol_hdl",
        "cholesterol_ldl", "hemoglobin",
    ]
    value: float
    unit: str
    recorded_at: datetime
    source: Literal["manual", "device", "lab"] = "manual"
    notes: Optional[str] = None
    is_anomaly: bool = False
    z_score: Optional[float] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "vital_logs"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING), ("vital_type", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("recorded_at", DESCENDING)]),
        ]


class HealthScore(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    score: float
    computed_at: datetime = Field(default_factory=datetime.utcnow)
    components: Dict[str, float] = Field(default_factory=dict)
    trend: Optional[Literal["improving", "stable", "declining"]] = None
    previous_score: Optional[float] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "health_scores"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [IndexModel([("user_id", ASCENDING), ("computed_at", DESCENDING)])]
