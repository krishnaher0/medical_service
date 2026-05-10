"""
schemas/health_profile.py
Pydantic v2 schemas for health profile, conditions, vitals, and health score.
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ── Health Profile ─────────────────────────────────────────────────────────────

class HealthProfileCreate(BaseModel):
    height_cm: Optional[float] = Field(None, gt=0, lt=300)
    weight_kg: Optional[float] = Field(None, gt=0, lt=700)
    gender: Optional[Literal["male", "female", "other", "prefer_not_to_say"]] = None
    smoking_status: Optional[Literal["never", "former", "current"]] = None
    alcohol_use: Optional[Literal["none", "occasional", "moderate", "heavy"]] = None
    exercise_frequency: Optional[Literal["sedentary", "light", "moderate", "active", "very_active"]] = None
    dietary_preference: Optional[str] = None
    allergies: List[str] = Field(default_factory=list)
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None


class HealthProfileUpdate(HealthProfileCreate):
    pass


class HealthProfileResponse(BaseModel):
    id: UUID
    user_id: UUID
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    bmi: Optional[float] = None
    gender: Optional[str] = None
    smoking_status: Optional[str] = None
    alcohol_use: Optional[str] = None
    exercise_frequency: Optional[str] = None
    dietary_preference: Optional[str] = None
    allergies: List[str] = []
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Health Condition ───────────────────────────────────────────────────────────

class HealthConditionCreate(BaseModel):
    condition_name: str = Field(..., min_length=2, max_length=200)
    icd10_code: Optional[str] = None
    severity: Optional[Literal["mild", "moderate", "severe"]] = None
    diagnosed_at: Optional[datetime] = None
    notes: Optional[str] = None


class HealthConditionResponse(BaseModel):
    id: UUID
    user_id: UUID
    condition_name: str
    icd10_code: Optional[str] = None
    severity: Optional[str] = None
    diagnosed_at: Optional[datetime] = None
    is_active: bool
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Vital Log ──────────────────────────────────────────────────────────────────

class VitalLogCreate(BaseModel):
    vital_type: Literal[
        "blood_pressure_systolic", "blood_pressure_diastolic",
        "heart_rate", "blood_glucose", "oxygen_saturation",
        "temperature", "weight", "respiratory_rate",
        "cholesterol_total", "cholesterol_hdl", "cholesterol_ldl", "hemoglobin",
    ]
    value: float = Field(..., gt=0)
    unit: str
    recorded_at: datetime
    source: Literal["manual", "device", "lab"] = "manual"
    notes: Optional[str] = None


class VitalLogResponse(BaseModel):
    id: UUID
    user_id: UUID
    vital_type: str
    value: float
    unit: str
    recorded_at: datetime
    source: str
    notes: Optional[str] = None
    is_anomaly: bool
    z_score: Optional[float] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Health Score ───────────────────────────────────────────────────────────────

class HealthScoreResponse(BaseModel):
    id: UUID
    user_id: UUID
    score: float
    computed_at: datetime
    components: Dict[str, float]
    trend: Optional[str] = None
    previous_score: Optional[float] = None

    model_config = {"from_attributes": True}


# ── FHIR Export ────────────────────────────────────────────────────────────────

class FHIRExportResponse(BaseModel):
    resourceType: str = "Bundle"
    id: str
    type: str = "collection"
    entry: List[dict] = []
