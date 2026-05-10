"""
api/v1/blood_bank.py
Blood bank search, inventory, requests, donor profile endpoints.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.blood_bank import (
    BloodBankResponse,
    BloodInventoryResponse,
    BloodRequestCreate,
    BloodRequestResponse,
    DonorProfileCreate,
    DonorProfileResponse,
)
from services import blood_bank_service

router = APIRouter(prefix="/blood-bank", tags=["Blood Bank"])


@router.get("/banks", response_model=List[BloodBankResponse])
async def find_blood_banks(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(default=25.0, gt=0, le=500),
    blood_group: str = Query(None),
    current_user=Depends(get_current_user),
) -> List[BloodBankResponse]:
    """Find blood banks near a location, sorted by distance."""
    return await blood_bank_service.find_nearby_blood_banks(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        blood_group=blood_group,
    )


@router.get("/banks/{bank_id}/inventory", response_model=List[BloodInventoryResponse])
async def get_inventory(
    bank_id: str,
    current_user=Depends(get_current_user),
) -> List[BloodInventoryResponse]:
    """Get blood inventory for a specific bank."""
    from uuid import UUID
    return await blood_bank_service.get_bank_inventory(UUID(bank_id))


@router.post("/requests", response_model=BloodRequestResponse, status_code=201)
async def create_request(
    body: BloodRequestCreate,
    current_user=Depends(get_current_user),
) -> BloodRequestResponse:
    """Create a blood request. Emergency requests auto-notify eligible donors."""
    return await blood_bank_service.create_blood_request(current_user.id, body)


@router.post("/requests/{request_id}/accept", response_model=BloodRequestResponse)
async def accept_request(
    request_id: str,
    current_user=Depends(get_current_user),
) -> BloodRequestResponse:
    """Accept a blood request as a donor (first-accept wins)."""
    from uuid import UUID
    return await blood_bank_service.accept_blood_request(UUID(request_id), current_user.id)


@router.post("/donor-profile", response_model=DonorProfileResponse, status_code=201)
async def create_donor_profile(
    body: DonorProfileCreate,
    current_user=Depends(get_current_user),
) -> DonorProfileResponse:
    """Register as a blood donor."""
    return await blood_bank_service.create_donor_profile(current_user.id, body)


@router.get("/donor-profile", response_model=DonorProfileResponse)
async def get_donor_profile(
    current_user=Depends(get_current_user),
) -> DonorProfileResponse:
    """Get your donor profile."""
    return await blood_bank_service.get_donor_profile(current_user.id)


@router.get("/compatibility/{blood_group}", response_model=List[str])
async def get_compatible_donors(
    blood_group: str,
    current_user=Depends(get_current_user),
) -> List[str]:
    """Get list of blood groups that can donate to the given recipient group."""
    return blood_bank_service.get_compatible_donors(blood_group)
