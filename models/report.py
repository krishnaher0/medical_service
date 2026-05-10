from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class HealthReport(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    reporter_user_id: UUID
    report_type: Literal["disease_outbreak", "environmental_hazard", "food_contamination", "water_quality", "air_quality", "other"]
    title: str
    description: str
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    location: Dict
    address: Optional[str] = None
    radius_km: float = 1.0
    status: Literal["pending", "verified", "rejected", "resolved"] = "pending"
    moderation_notes: Optional[str] = None
    ai_moderation_score: Optional[float] = None
    is_ai_approved: Optional[bool] = None
    upvotes: int = 0
    downvotes: int = 0
    view_count: int = 0
    attachments: List[str] = Field(default_factory=list)
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "health_reports"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("reporter_user_id", ASCENDING)]),
            IndexModel([("location", "2dsphere")]),
            IndexModel([("status", ASCENDING)]),
            IndexModel([("created_at", DESCENDING)]),
        ]


class ReportVote(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    report_id: UUID
    user_id: UUID
    vote: Literal["up", "down"]

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "report_votes"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("report_id", ASCENDING), ("user_id", ASCENDING)], unique=True),
        ]
