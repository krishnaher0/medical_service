"""
schemas/ambulance.py
Pydantic v2 schemas for ambulance booking and tracking.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    longitude: float = Field(..., ge=-180, le=180)
    latitude: float = Field(..., ge=-90, le=90)

    def to_geojson(self) -> dict:
        return {"type": "Point", "coordinates": [self.longitude, self.latitude]}


class EmergencyRequestCreate(BaseModel):
    pickup_location: GeoPoint
    destination_location: Optional[GeoPoint] = None
    pickup_address: Optional[str] = None
    destination_address: Optional[str] = None
    emergency_type: Optional[str] = None
    notes: Optional[str] = None


class EmergencyRequestResponse(BaseModel):
    id: UUID
    patient_user_id: UUID
    ambulance_id: Optional[UUID] = None
    status: str
    emergency_type: Optional[str] = None
    pickup_address: Optional[str] = None
    destination_address: Optional[str] = None
    estimated_arrival_minutes: Optional[float] = None
    distance_km: Optional[float] = None
    requested_at: datetime
    accepted_at: Optional[datetime] = None
    arrived_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AmbulanceResponse(BaseModel):
    id: UUID
    registration_number: str
    vehicle_type: str
    hospital_name: Optional[str] = None
    is_available: bool
    equipment: List[str]
    distance_km: Optional[float] = None
    eta_minutes: Optional[float] = None

    model_config = {"from_attributes": True}


class LocationUpdatePayload(BaseModel):
    """WebSocket payload from ambulance driver."""
    longitude: float = Field(..., ge=-180, le=180)
    latitude: float = Field(..., ge=-90, le=90)
    speed_kmh: Optional[float] = None
    heading_degrees: Optional[float] = None
    booking_id: Optional[str] = None


class TrackingUpdate(BaseModel):
    """WebSocket broadcast to patient."""
    ambulance_id: str
    longitude: float
    latitude: float
    speed_kmh: Optional[float] = None
    heading_degrees: Optional[float] = None
    eta_minutes: Optional[float] = None
    timestamp: datetime
