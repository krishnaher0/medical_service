"""
schemas/rewards.py
Pydantic v2 schemas for rewards, badges, leaderboard.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class UserPointsResponse(BaseModel):
    user_id: UUID
    total_points: int
    weekly_points: int
    level: str

    model_config = {"from_attributes": True}


class BadgeResponse(BaseModel):
    id: UUID
    name: str
    description: str
    icon_url: Optional[str] = None
    category: str
    reward_points: int

    model_config = {"from_attributes": True}


class UserBadgeResponse(BaseModel):
    id: UUID
    badge: BadgeResponse
    awarded_at: datetime
    is_new: bool

    model_config = {"from_attributes": True}


class RewardCatalogResponse(BaseModel):
    id: UUID
    name: str
    description: str
    category: str
    points_cost: int
    stock: Optional[int] = None
    is_active: bool
    image_url: Optional[str] = None
    partner_name: Optional[str] = None
    expires_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class RedeemRewardRequest(BaseModel):
    reward_id: UUID


class UserRewardResponse(BaseModel):
    id: UUID
    reward_id: UUID
    points_spent: int
    redeemed_at: datetime
    status: str
    redemption_code: Optional[str] = None

    model_config = {"from_attributes": True}


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: str
    display_name: Optional[str] = None
    points: float
    level: Optional[str] = None


class LeaderboardResponse(BaseModel):
    period: Literal["weekly", "alltime"]
    entries: List[LeaderboardEntry]
    my_rank: Optional[int] = None
    my_points: Optional[float] = None
