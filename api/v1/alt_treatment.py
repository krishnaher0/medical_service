"""
api/v1/alt_treatment.py
Alternative treatment search and listing endpoints.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.alt_treatment import (
    AltTreatmentResponse,
    SymptomSearchRequest,
    TreatmentSuggestionResponse,
)
from services import alt_treatment_service

router = APIRouter(prefix="/alt-treatment", tags=["Alternative Treatment"])


@router.post("/search", response_model=List[TreatmentSuggestionResponse])
async def search_by_symptoms(
    body: SymptomSearchRequest,
    current_user=Depends(get_current_user),
) -> List[TreatmentSuggestionResponse]:
    """Search alternative treatments by symptoms."""
    return await alt_treatment_service.search_treatments_by_symptoms(body)


@router.get("", response_model=List[AltTreatmentResponse])
async def list_treatments(
    category: Optional[str] = Query(None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user=Depends(get_current_user),
) -> List[AltTreatmentResponse]:
    """List alternative treatments, optionally filtered by category."""
    return await alt_treatment_service.list_treatments(category=category, limit=limit)


@router.get("/{treatment_id}", response_model=AltTreatmentResponse)
async def get_treatment(
    treatment_id: str,
    current_user=Depends(get_current_user),
) -> AltTreatmentResponse:
    """Get a specific alternative treatment."""
    from uuid import UUID
    return await alt_treatment_service.get_treatment(UUID(treatment_id))
