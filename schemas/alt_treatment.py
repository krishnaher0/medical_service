"""
schemas/alt_treatment.py
Pydantic v2 schemas for alternative treatments.
"""
from __future__ import annotations

from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class AltTreatmentResponse(BaseModel):
    id: UUID
    name: str
    category: str
    description: str
    benefits: List[str]
    contraindications: List[str]
    evidence_level: str
    references: List[str]
    is_verified: bool

    model_config = {"from_attributes": True}


class SymptomSearchRequest(BaseModel):
    symptoms: List[str] = Field(..., min_length=1)
    max_results: int = Field(default=5, ge=1, le=20)


class TreatmentSuggestionResponse(BaseModel):
    treatment: AltTreatmentResponse
    relevance_score: float
    matched_symptoms: List[str]
