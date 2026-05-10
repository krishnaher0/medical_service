"""
api/v1/reports.py
Community health report endpoints.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.report import (
    HealthReportCreate,
    HealthReportResponse,
    NearbyReportsParams,
    ReportVoteRequest,
)
from services import report_service

router = APIRouter(prefix="/reports", tags=["Health Reports"])


@router.post("", response_model=HealthReportResponse, status_code=201)
async def create_report(
    body: HealthReportCreate,
    current_user=Depends(get_current_user),
) -> HealthReportResponse:
    """Submit a community health report."""
    return await report_service.create_report(current_user.id, body)


@router.get("", response_model=List[HealthReportResponse])
async def list_reports(
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: float = Query(default=10.0, gt=0, le=200),
    report_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    limit: int = Query(default=20, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    current_user=Depends(get_current_user),
) -> List[HealthReportResponse]:
    """List health reports, optionally filtered by location."""
    return await report_service.list_reports(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        report_type=report_type,
        severity=severity,
        limit=limit,
        skip=skip,
    )


@router.get("/{report_id}", response_model=HealthReportResponse)
async def get_report(
    report_id: str,
    current_user=Depends(get_current_user),
) -> HealthReportResponse:
    """Get a specific health report."""
    from uuid import UUID
    return await report_service.get_report(UUID(report_id))


@router.post("/{report_id}/vote", response_model=HealthReportResponse)
async def vote_report(
    report_id: str,
    body: ReportVoteRequest,
    current_user=Depends(get_current_user),
) -> HealthReportResponse:
    """Upvote or downvote a health report."""
    from uuid import UUID
    return await report_service.vote_report(UUID(report_id), current_user.id, body.vote)
