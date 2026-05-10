"""
schemas/health_history.py
Pydantic v2 schemas for disease episodes, activity logs, donations, insights.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class DiseaseEpisodeCreate(BaseModel):
    disease_name: str = Field(..., min_length=2, max_length=200)
    icd10_code: Optional[str] = None
    symptoms: List[str] = Field(default_factory=list)
    onset_date: datetime
    recovery_date: Optional[datetime] = None
    severity: Optional[Literal["mild", "moderate", "severe", "critical"]] = None
    treatment_notes: Optional[str] = None
    hospitalized: bool = False


class DiseaseEpisodeResponse(BaseModel):
    id: UUID
    user_id: UUID
    disease_name: str
    icd10_code: Optional[str] = None
    symptoms: List[str]
    onset_date: datetime
    recovery_date: Optional[datetime] = None
    severity: Optional[str] = None
    treatment_notes: Optional[str] = None
    hospitalized: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ActivityLogCreate(BaseModel):
    activity_type: str = Field(..., min_length=2, max_length=100)
    duration_minutes: float = Field(..., gt=0)
    calories_burned: Optional[float] = Field(None, ge=0)
    distance_km: Optional[float] = Field(None, ge=0)
    steps: Optional[int] = Field(None, ge=0)
    heart_rate_avg: Optional[float] = Field(None, gt=0)
    recorded_at: datetime


class ActivityLogResponse(BaseModel):
    id: UUID
    user_id: UUID
    activity_type: str
    duration_minutes: float
    calories_burned: Optional[float] = None
    distance_km: Optional[float] = None
    steps: Optional[int] = None
    heart_rate_avg: Optional[float] = None
    recorded_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class DonationRecordCreate(BaseModel):
    donation_type: Literal["whole_blood", "plasma", "platelets", "organ"]
    donated_at: datetime
    blood_bank_id: Optional[UUID] = None
    volume_ml: Optional[float] = Field(None, gt=0)
    notes: Optional[str] = None


class DonationRecordResponse(BaseModel):
    id: UUID
    user_id: UUID
    donation_type: str
    donated_at: datetime
    blood_bank_id: Optional[UUID] = None
    volume_ml: Optional[float] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class HealthInsightResponse(BaseModel):
    id: UUID
    user_id: UUID
    insight_type: str
    title: str
    body: str
    confidence: float
    supporting_data: Dict[str, Any]
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TimelineEntry(BaseModel):
    """Unified timeline entry for the health history view."""
    entry_type: Literal["disease_episode", "activity", "donation", "vital", "insight"]
    entry_id: UUID
    title: str
    description: Optional[str] = None
    occurred_at: datetime
    metadata: Dict[str, Any] = Field(default_factory=dict)
