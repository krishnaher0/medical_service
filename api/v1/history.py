"""
api/v1/history.py
Health history endpoints: disease episodes, activities, donations, timeline.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.health_history import (
    ActivityLogCreate,
    ActivityLogResponse,
    DiseaseEpisodeCreate,
    DiseaseEpisodeResponse,
    DonationRecordCreate,
    DonationRecordResponse,
    HealthInsightResponse,
    TimelineEntry,
)
from services import history_service

router = APIRouter(prefix="/history", tags=["Health History"])


@router.post("/episodes", response_model=DiseaseEpisodeResponse, status_code=201)
async def create_episode(
    body: DiseaseEpisodeCreate,
    current_user=Depends(get_current_user),
) -> DiseaseEpisodeResponse:
    """Record a new disease episode."""
    return await history_service.create_episode(current_user.id, body)


@router.get("/episodes", response_model=List[DiseaseEpisodeResponse])
async def list_episodes(
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0),
    current_user=Depends(get_current_user),
) -> List[DiseaseEpisodeResponse]:
    """List disease episodes."""
    return await history_service.list_episodes(current_user.id, limit=limit, skip=skip)


@router.get("/episodes/{episode_id}", response_model=DiseaseEpisodeResponse)
async def get_episode(
    episode_id: str,
    current_user=Depends(get_current_user),
) -> DiseaseEpisodeResponse:
    """Get a specific disease episode."""
    from uuid import UUID
    return await history_service.get_episode(current_user.id, UUID(episode_id))


@router.delete("/episodes/{episode_id}", status_code=200)
async def delete_episode(
    episode_id: str,
    current_user=Depends(get_current_user),
) -> dict:
    """Soft-delete a disease episode."""
    from uuid import UUID
    await history_service.delete_episode(current_user.id, UUID(episode_id))
    return {"message": "Episode deleted successfully"}


@router.post("/activities", response_model=ActivityLogResponse, status_code=201)
async def log_activity(
    body: ActivityLogCreate,
    current_user=Depends(get_current_user),
) -> ActivityLogResponse:
    """Log a physical activity."""
    return await history_service.log_activity(current_user.id, body)


@router.get("/activities", response_model=List[ActivityLogResponse])
async def list_activities(
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0),
    current_user=Depends(get_current_user),
) -> List[ActivityLogResponse]:
    """List activity logs."""
    return await history_service.list_activities(current_user.id, limit=limit, skip=skip)


@router.post("/donations", response_model=DonationRecordResponse, status_code=201)
async def add_donation(
    body: DonationRecordCreate,
    current_user=Depends(get_current_user),
) -> DonationRecordResponse:
    """Record a blood/organ donation."""
    return await history_service.add_donation(current_user.id, body)


@router.get("/donations", response_model=List[DonationRecordResponse])
async def list_donations(
    current_user=Depends(get_current_user),
) -> List[DonationRecordResponse]:
    """List donation records."""
    return await history_service.list_donations(current_user.id)


@router.get("/insights", response_model=List[HealthInsightResponse])
async def list_insights(
    limit: int = Query(default=10, ge=1, le=50),
    current_user=Depends(get_current_user),
) -> List[HealthInsightResponse]:
    """List AI-generated health insights."""
    return await history_service.list_insights(current_user.id, limit=limit)


@router.patch("/insights/{insight_id}/read", status_code=200)
async def mark_insight_read(
    insight_id: str,
    current_user=Depends(get_current_user),
) -> dict:
    """Mark an insight as read."""
    from uuid import UUID
    await history_service.mark_insight_read(current_user.id, UUID(insight_id))
    return {"message": "Insight marked as read"}


@router.get("/timeline", response_model=List[TimelineEntry])
async def get_timeline(
    limit: int = Query(default=30, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    current_user=Depends(get_current_user),
) -> List[TimelineEntry]:
    """Get unified chronological health timeline."""
    return await history_service.get_timeline(current_user.id, limit=limit, skip=skip)
