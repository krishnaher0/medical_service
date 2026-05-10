"""
schemas/goals.py
Pydantic v2 schemas for goals and goal templates.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class GoalTemplateResponse(BaseModel):
    id: UUID
    title: str
    description: str
    goal_type: str
    category: str
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    is_recurring: bool
    recurrence: str
    reward_points: int

    model_config = {"from_attributes": True}


class GoalCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = None
    goal_type: Literal["boolean", "numeric", "duration", "streak", "composite"]
    category: str
    target_value: Optional[float] = Field(None, gt=0)
    target_unit: Optional[str] = None
    date: datetime
    is_recurring: bool = False
    recurrence: Literal["daily", "weekly", "monthly"] = "daily"
    reward_points: int = Field(default=10, ge=0)


class GoalUpdateProgress(BaseModel):
    value_achieved: float = Field(..., ge=0)
    evidence: Optional[Dict[str, Any]] = None


class GoalResponse(BaseModel):
    id: UUID
    user_id: UUID
    template_id: Optional[UUID] = None
    title: str
    description: Optional[str] = None
    goal_type: str
    category: str
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    value_achieved: Optional[float] = None
    is_completed: bool
    completed_at: Optional[datetime] = None
    date: datetime
    is_recurring: bool
    recurrence: str
    reward_points: int
    streak_count: int
    source: str
    created_at: datetime

    model_config = {"from_attributes": True}


class GoalSuggestion(BaseModel):
    title: str
    description: str
    goal_type: str
    category: str
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    rationale: str


class GoalSuggestionsResponse(BaseModel):
    suggestions: List[GoalSuggestion]
