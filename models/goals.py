from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class GoalTemplate(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    title: str
    description: str
    goal_type: Literal["boolean", "numeric", "duration", "streak", "composite"]
    category: Literal["fitness", "nutrition", "medication", "mental_health", "sleep", "hydration", "monitoring", "social"]
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    is_recurring: bool = True
    recurrence: Literal["daily", "weekly", "monthly"] = "daily"
    reward_points: int = 10
    icon: Optional[str] = None
    is_active: bool = True

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "goal_templates"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("category", ASCENDING)]),
            IndexModel([("is_active", ASCENDING)]),
        ]


class Goal(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    template_id: Optional[UUID] = None
    title: str
    description: Optional[str] = None
    goal_type: Literal["boolean", "numeric", "duration", "streak", "composite"]
    category: str
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    value_achieved: Optional[float] = None
    is_completed: bool = False
    completed_at: Optional[datetime] = None
    date: datetime
    is_recurring: bool = True
    recurrence: Literal["daily", "weekly", "monthly"] = "daily"
    reward_points: int = 10
    streak_count: int = 0
    evidence: Optional[Dict[str, Any]] = None
    source: Literal["template", "custom", "ai_suggested", "chat"] = "template"
    sub_goal_ids: List[UUID] = Field(default_factory=list)
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "goals"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("date", DESCENDING)]),
            IndexModel([("user_id", ASCENDING), ("is_completed", ASCENDING)]),
            IndexModel([("date", ASCENDING)]),
        ]


class GoalCompletion(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    goal_id: UUID
    completed_at: datetime = Field(default_factory=datetime.utcnow)
    points_awarded: int = 0
    evidence: Optional[Dict[str, Any]] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "goal_completions"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("goal_id", ASCENDING)]),
            IndexModel([("completed_at", DESCENDING)]),
        ]
