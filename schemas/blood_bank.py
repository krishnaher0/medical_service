"""
schemas/blood_bank.py
Pydantic v2 schemas for blood bank, inventory, requests, donor profiles.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

BLOOD_GROUP_TYPE = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


class BloodBankResponse(BaseModel):
    id: UUID
    name: str
    address: str
    phone: str
    email: Optional[str] = None
    is_active: bool
    operating_hours: Optional[str] = None
    accepts_walk_in: bool
    distance_km: Optional[float] = None

    model_config = {"from_attributes": True}


class BloodInventoryResponse(BaseModel):
    blood_group: BLOOD_GROUP_TYPE
    units_available: int
    units_reserved: int
    last_updated: datetime

    model_config = {"from_attributes": True}


class BloodBankSearchParams(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(default=25.0, gt=0, le=500)
    blood_group: Optional[BLOOD_GROUP_TYPE] = None


class BloodRequestCreate(BaseModel):
    blood_group: BLOOD_GROUP_TYPE
    units_needed: int = Field(default=1, ge=1, le=20)
    urgency: Literal["routine", "urgent", "emergency"] = "routine"
    hospital_name: Optional[str] = None
    hospital_latitude: Optional[float] = Field(None, ge=-90, le=90)
    hospital_longitude: Optional[float] = Field(None, ge=-180, le=180)
    patient_name: Optional[str] = None
    notes: Optional[str] = None


class BloodRequestResponse(BaseModel):
    id: UUID
    requester_user_id: UUID
    blood_group: str
    units_needed: int
    urgency: str
    hospital_name: Optional[str] = None
    status: str
    notified_donor_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class DonorProfileCreate(BaseModel):
    blood_group: BLOOD_GROUP_TYPE
    is_available_to_donate: bool = True
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    notification_radius_km: float = Field(default=25.0, gt=0)
    medical_conditions: List[str] = Field(default_factory=list)


class DonorProfileResponse(BaseModel):
    id: UUID
    user_id: UUID
    blood_group: str
    is_available_to_donate: bool
    last_donation_date: Optional[datetime] = None
    total_donations: int
    is_eligible: bool
    notification_radius_km: float
    created_at: datetime

    model_config = {"from_attributes": True}
