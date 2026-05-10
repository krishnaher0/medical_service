"""
schemas/report.py
Pydantic v2 schemas for community health reports.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class HealthReportCreate(BaseModel):
    report_type: Literal[
        "disease_outbreak", "environmental_hazard", "food_contamination",
        "water_quality", "air_quality", "other",
    ]
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=10, max_length=2000)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    address: Optional[str] = None
    radius_km: float = Field(default=1.0, gt=0, le=100)


class HealthReportResponse(BaseModel):
    id: UUID
    reporter_user_id: UUID
    report_type: str
    title: str
    description: str
    severity: str
    address: Optional[str] = None
    radius_km: float
    status: str
    upvotes: int
    downvotes: int
    view_count: int
    attachments: List[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ReportVoteRequest(BaseModel):
    vote: Literal["up", "down"]


class NearbyReportsParams(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(default=10.0, gt=0, le=200)
    report_type: Optional[str] = None
    severity: Optional[str] = None
