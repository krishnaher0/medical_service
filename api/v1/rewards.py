"""
api/v1/rewards.py
Rewards, badges, leaderboard, catalog, redemption endpoints.
"""
from __future__ import annotations

from typing import List, Literal

from fastapi import APIRouter, Depends, Query

from core.dependencies import get_current_user
from schemas.rewards import (
    LeaderboardResponse,
    RewardCatalogResponse,
    RedeemRewardRequest,
    UserBadgeResponse,
    UserPointsResponse,
    UserRewardResponse,
)
from services import rewards_service

router = APIRouter(prefix="/rewards", tags=["Rewards"])


@router.get("/points", response_model=UserPointsResponse)
async def get_my_points(
    current_user=Depends(get_current_user),
) -> UserPointsResponse:
    """Get current user's points and level."""
    return await rewards_service.get_user_points(current_user.id)


@router.get("/badges", response_model=List[UserBadgeResponse])
async def get_my_badges(
    current_user=Depends(get_current_user),
) -> List[UserBadgeResponse]:
    """Get all badges earned by the current user."""
    return await rewards_service.get_user_badges(current_user.id)


@router.get("/leaderboard", response_model=LeaderboardResponse)
async def get_leaderboard(
    period: Literal["weekly", "alltime"] = Query(default="weekly"),
    limit: int = Query(default=20, ge=1, le=100),
    current_user=Depends(get_current_user),
) -> LeaderboardResponse:
    """Get the points leaderboard."""
    return await rewards_service.get_leaderboard(
        period=period,
        user_id=str(current_user.id),
        limit=limit,
    )


@router.get("/catalog", response_model=List[RewardCatalogResponse])
async def list_catalog(
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(get_current_user),
) -> List[RewardCatalogResponse]:
    """Browse the rewards catalog."""
    return await rewards_service.list_catalog(limit=limit)


@router.post("/redeem", response_model=UserRewardResponse, status_code=201)
async def redeem_reward(
    body: RedeemRewardRequest,
    current_user=Depends(get_current_user),
) -> UserRewardResponse:
    """Redeem a reward from the catalog using points."""
    return await rewards_service.redeem_reward(current_user.id, body.reward_id)


@router.get("/history", response_model=List[UserRewardResponse])
async def redemption_history(
    current_user=Depends(get_current_user),
) -> List[UserRewardResponse]:
    """Get reward redemption history."""
    from models.rewards import UserReward
    rewards = await UserReward.find(
        UserReward.user_id == current_user.id
    ).sort(-UserReward.redeemed_at).to_list()
    return [
        UserRewardResponse(
            id=r.id, reward_id=r.reward_id, points_spent=r.points_spent,
            redeemed_at=r.redeemed_at, status=r.status,
            redemption_code=r.redemption_code,
        )
        for r in rewards
    ]
