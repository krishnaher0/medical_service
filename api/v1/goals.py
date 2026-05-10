"""
api/v1/goals.py
Goals endpoints: CRUD, progress update, AI suggestions.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.goals import (
    GoalCreate,
    GoalResponse,
    GoalSuggestionsResponse,
    GoalUpdateProgress,
)
from services import goals_service

router = APIRouter(prefix="/goals", tags=["Goals"])


@router.post("", response_model=GoalResponse, status_code=201)
async def create_goal(
    body: GoalCreate,
    current_user=Depends(get_current_user),
) -> GoalResponse:
    """Create a custom goal."""
    return await goals_service.create_goal(current_user.id, body)


@router.get("", response_model=List[GoalResponse])
async def list_goals(
    date: Optional[datetime] = Query(None, description="Filter by date (ISO format)"),
    completed_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(get_current_user),
) -> List[GoalResponse]:
    """List goals, optionally filtered by date."""
    return await goals_service.list_goals(
        current_user.id,
        date=date,
        completed_only=completed_only,
        limit=limit,
    )


@router.patch("/{goal_id}/progress", response_model=GoalResponse)
async def update_progress(
    goal_id: str,
    body: GoalUpdateProgress,
    current_user=Depends(get_current_user),
) -> GoalResponse:
    """Update goal progress. Automatically completes if target is reached."""
    from uuid import UUID
    return await goals_service.update_progress(current_user.id, UUID(goal_id), body)


@router.delete("/{goal_id}", status_code=200)
async def delete_goal(
    goal_id: str,
    current_user=Depends(get_current_user),
) -> dict:
    """Soft-delete a goal."""
    from uuid import UUID
    await goals_service.delete_goal(current_user.id, UUID(goal_id))
    return {"message": "Goal deleted successfully"}


@router.post("/suggest", response_model=GoalSuggestionsResponse)
async def suggest_goals(
    current_user=Depends(get_current_user),
) -> GoalSuggestionsResponse:
    """
    Get 3 AI-generated personalised goal suggestions.
    Suggestions are NOT auto-created — user must explicitly create them.
    """
    return await goals_service.suggest_goals(current_user.id)
