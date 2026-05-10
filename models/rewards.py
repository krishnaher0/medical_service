from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

LEVEL_THRESHOLDS: Dict[str, int] = {
    "Seed": 0, "Sprout": 500, "Bloom": 2_000,
    "Thrive": 5_000, "Vitality": 12_000, "Guardian": 30_000,
}


def compute_level(total_points: int) -> str:
    level = "Seed"
    for name, threshold in LEVEL_THRESHOLDS.items():
        if total_points >= threshold:
            level = name
    return level


class UserPoints(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    total_points: int = 0
    weekly_points: int = 0
    level: str = "Seed"
    level_updated_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()
        new_level = compute_level(self.total_points)
        if new_level != self.level:
            self.level = new_level
            self.level_updated_at = datetime.utcnow()

    class Settings:
        name = "user_points"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)], unique=True),
            IndexModel([("total_points", DESCENDING)]),
        ]


class Badge(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    name: str
    description: str
    icon_url: Optional[str] = None
    category: Literal["goals", "medication", "activity", "social", "milestone", "special"]
    conditions: Dict[str, Any] = Field(default_factory=dict)
    reward_points: int = 0
    is_active: bool = True

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "badges"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [IndexModel([("is_active", ASCENDING)])]


class UserBadge(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    badge_id: UUID
    awarded_at: datetime = Field(default_factory=datetime.utcnow)
    is_new: bool = True

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "user_badges"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("badge_id", ASCENDING)], unique=True),
        ]


class RewardCatalog(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    name: str
    description: str
    category: Literal["discount", "voucher", "service", "merchandise", "donation"]
    points_cost: int
    stock: Optional[int] = None
    is_active: bool = True
    image_url: Optional[str] = None
    partner_name: Optional[str] = None
    expires_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "reward_catalog"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [IndexModel([("is_active", ASCENDING)])]


class UserReward(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    reward_id: UUID
    points_spent: int
    redeemed_at: datetime = Field(default_factory=datetime.utcnow)
    status: Literal["pending", "fulfilled", "cancelled"] = "pending"
    redemption_code: Optional[str] = None
    notes: Optional[str] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "user_rewards"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("redeemed_at", DESCENDING)]),
        ]
