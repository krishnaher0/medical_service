"""
api/v1/profile.py
Health profile, conditions, vitals, health score, FHIR export endpoints.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.health_profile import (
    FHIRExportResponse,
    HealthConditionCreate,
    HealthConditionResponse,
    HealthProfileCreate,
    HealthProfileResponse,
    HealthScoreResponse,
    VitalLogCreate,
    VitalLogResponse,
)
from services import profile_service

router = APIRouter(prefix="/profile", tags=["Health Profile"])


@router.get("", response_model=HealthProfileResponse)
async def get_profile(current_user=Depends(get_current_user)) -> HealthProfileResponse:
    """Get or create the current user's health profile."""
    return await profile_service.get_or_create_profile(current_user.id)


@router.put("", response_model=HealthProfileResponse)
async def update_profile(
    body: HealthProfileCreate,
    current_user=Depends(get_current_user),
) -> HealthProfileResponse:
    """Update health profile."""
    return await profile_service.update_profile(current_user.id, body)


@router.post("/conditions", response_model=HealthConditionResponse, status_code=201)
async def add_condition(
    body: HealthConditionCreate,
    current_user=Depends(get_current_user),
) -> HealthConditionResponse:
    """Add a health condition."""
    return await profile_service.add_condition(current_user.id, body)


@router.get("/conditions", response_model=List[HealthConditionResponse])
async def list_conditions(
    current_user=Depends(get_current_user),
) -> List[HealthConditionResponse]:
    """List all health conditions."""
    return await profile_service.list_conditions(current_user.id)


@router.delete("/conditions/{condition_id}", status_code=200)
async def delete_condition(
    condition_id: str,
    current_user=Depends(get_current_user),
) -> dict:
    """Soft-delete a health condition."""
    from uuid import UUID
    await profile_service.delete_condition(current_user.id, UUID(condition_id))
    return {"message": "Condition deleted successfully"}


@router.post("/vitals", response_model=VitalLogResponse, status_code=201)
async def log_vital(
    body: VitalLogCreate,
    current_user=Depends(get_current_user),
) -> VitalLogResponse:
    """Log a vital sign measurement."""
    return await profile_service.log_vital(current_user.id, body)


@router.get("/vitals", response_model=List[VitalLogResponse])
async def list_vitals(
    vital_type: Optional[str] = Query(None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(get_current_user),
) -> List[VitalLogResponse]:
    """List vital sign logs."""
    return await profile_service.list_vitals(current_user.id, vital_type=vital_type, limit=limit)


@router.get("/health-score", response_model=HealthScoreResponse)
async def get_health_score(
    recompute: bool = Query(default=False),
    current_user=Depends(get_current_user),
) -> HealthScoreResponse:
    """Get the latest health score, optionally recomputing it."""
    if recompute:
        return await profile_service.compute_health_score(current_user.id)
    score = await profile_service.get_latest_health_score(current_user.id)
    if not score:
        return await profile_service.compute_health_score(current_user.id)
    return score


@router.get("/fhir-export", response_model=FHIRExportResponse)
async def fhir_export(current_user=Depends(get_current_user)) -> FHIRExportResponse:
    """Export health data as a FHIR R4 Bundle."""
    return await profile_service.export_fhir(current_user.id)
