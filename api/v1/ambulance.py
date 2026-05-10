"""
api/v1/ambulance.py
Ambulance booking, nearest search, and request management endpoints.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user, require_role
from schemas.ambulance import (
    AmbulanceResponse,
    EmergencyRequestCreate,
    EmergencyRequestResponse,
)
from services import ambulance_service

router = APIRouter(prefix="/ambulance", tags=["Ambulance"])


@router.get("/nearest", response_model=List[AmbulanceResponse])
async def find_nearest(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(default=20.0, gt=0, le=100),
    current_user=Depends(get_current_user),
) -> List[AmbulanceResponse]:
    """Find nearest available ambulances."""
    return await ambulance_service.find_nearest_ambulances(
        latitude=latitude, longitude=longitude, radius_km=radius_km
    )


@router.post("/request", response_model=EmergencyRequestResponse, status_code=201)
async def request_ambulance(
    body: EmergencyRequestCreate,
    current_user=Depends(get_current_user),
) -> EmergencyRequestResponse:
    """Create an emergency ambulance request."""
    return await ambulance_service.create_emergency_request(current_user.id, body)


@router.get("/request/{request_id}", response_model=EmergencyRequestResponse)
async def get_request(
    request_id: str,
    current_user=Depends(get_current_user),
) -> EmergencyRequestResponse:
    """Get status of an emergency request."""
    from uuid import UUID
    return await ambulance_service.get_request(UUID(request_id), current_user.id)


@router.patch("/request/{request_id}/complete", response_model=EmergencyRequestResponse)
async def complete_request(
    request_id: str,
    current_user=Depends(require_role("ambulance_driver", "admin")),
) -> EmergencyRequestResponse:
    """Mark an emergency request as completed (driver only)."""
    from uuid import UUID
    return await ambulance_service.complete_request(UUID(request_id), current_user.id)
