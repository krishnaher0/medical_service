"""
services/rewards_service.py
Points calculation, badge checker, leaderboard (Redis sorted sets), level management.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from core.exceptions import BadRequestError, NotFoundError
from models.rewards import (
    Badge,
    RewardCatalog,
    UserBadge,
    UserPoints,
    UserReward,
    compute_level,
)
from schemas.rewards import (
    BadgeResponse,
    LeaderboardEntry,
    LeaderboardResponse,
    RewardCatalogResponse,
    UserBadgeResponse,
    UserPointsResponse,
    UserRewardResponse,
)

logger = logging.getLogger(__name__)

# Points awarded per event type
EVENT_POINTS: Dict[str, int] = {
    "goal_completed": 10,
    "daily_checkin": 5,
    "vital_logged": 3,
    "medicine_taken": 5,
    "blood_donated": 50,
    "report_submitted": 10,
    "profile_completed": 20,
    "streak_7_days": 30,
    "streak_30_days": 100,
}


async def process_reward_event(
    user_id: str,
    event_type: str,
    metadata: Dict[str, Any],
) -> UserPointsResponse:
    """
    Process a reward event: add points, update leaderboard, check badges.
    Uses atomic MongoDB $inc for thread-safe point updates.
    """
    points = metadata.get("points") or EVENT_POINTS.get(event_type, 0)
    if points <= 0:
        logger.debug("No points for event_type=%s", event_type)
        user_pts = await _get_or_create_user_points(UUID(user_id))
        return _points_to_response(user_pts)

    # Atomic increment via Motor (bypasses Beanie for atomicity)
    from core.database import get_database
    db = get_database()

    result = await db["user_points"].find_one_and_update(
        {"user_id": UUID(user_id)},
        {
            "$inc": {"total_points": points, "weekly_points": points},
            "$setOnInsert": {"user_id": UUID(user_id), "level": "Seed"},
        },
        upsert=True,
        return_document=True,
    )

    # Recompute level
    total = result.get("total_points", 0)
    new_level = compute_level(total)
    if result.get("level") != new_level:
        await db["user_points"].update_one(
            {"user_id": UUID(user_id)},
            {"$set": {"level": new_level}},
        )

    # Update Redis leaderboard
    await _update_leaderboard(user_id, points)

    # Check badges
    await check_badges(UUID(user_id))

    user_pts = await _get_or_create_user_points(UUID(user_id))
    logger.info("Reward event '%s' for user %s: +%d pts (total=%d)", event_type, user_id, points, user_pts.total_points)
    return _points_to_response(user_pts)


async def _update_leaderboard(user_id: str, points: int) -> None:
    """Update Redis sorted set leaderboards."""
    try:
        from core.redis import get_redis_pool
        redis = get_redis_pool()
        pipe = redis.pipeline()
        pipe.zincrby("leaderboard:weekly", points, user_id)
        pipe.zincrby("leaderboard:alltime", points, user_id)
        await pipe.execute()
    except Exception as exc:
        logger.warning("Leaderboard update failed: %s", exc)


async def check_badges(user_id: UUID) -> List[UserBadge]:
    """
    Evaluate all active badges against user stats.
    Award any badges whose conditions are met and not yet awarded.
    """
    # Get user stats
    user_pts = await _get_or_create_user_points(user_id)
    from models.goals import GoalCompletion
    goals_completed = await GoalCompletion.find(GoalCompletion.user_id == user_id).count()

    stats = {
        "total_points": user_pts.total_points,
        "goals_completed": goals_completed,
        "level": user_pts.level,
    }

    # Get already-awarded badge IDs
    awarded = await UserBadge.find(UserBadge.user_id == user_id).to_list()
    awarded_ids = {ub.badge_id for ub in awarded}

    # Evaluate all active badges
    all_badges = await Badge.find(Badge.is_active == True).to_list()  # noqa: E712
    newly_awarded = []

    for badge in all_badges:
        if badge.id in awarded_ids:
            continue
        if _evaluate_conditions(badge.conditions, stats):
            user_badge = UserBadge(user_id=user_id, badge_id=badge.id)
            await user_badge.insert()
            newly_awarded.append(user_badge)

            # Award badge points
            if badge.reward_points > 0:
                await _update_leaderboard(str(user_id), badge.reward_points)

            logger.info("Badge '%s' awarded to user %s", badge.name, user_id)

    return newly_awarded


def _evaluate_conditions(conditions: Dict[str, Any], stats: Dict[str, Any]) -> bool:
    """
    Evaluate badge conditions against user stats.
    Condition format: {"stat_name": {"gte": value}} or {"stat_name": {"eq": value}}
    """
    for stat_name, rule in conditions.items():
        stat_value = stats.get(stat_name)
        if stat_value is None:
            return False
        if "gte" in rule and stat_value < rule["gte"]:
            return False
        if "lte" in rule and stat_value > rule["lte"]:
            return False
        if "eq" in rule and stat_value != rule["eq"]:
            return False
        if "gt" in rule and stat_value <= rule["gt"]:
            return False
    return True


async def get_leaderboard(
    period: str,
    user_id: Optional[str] = None,
    limit: int = 20,
) -> LeaderboardResponse:
    """Get leaderboard from Redis sorted set."""
    from core.redis import get_redis_pool
    redis = get_redis_pool()

    key = f"leaderboard:{period}"
    raw = await redis.zrevrange(key, 0, limit - 1, withscores=True)

    entries = []
    for rank, (uid, score) in enumerate(raw, start=1):
        entries.append(LeaderboardEntry(
            rank=rank,
            user_id=uid,
            points=score,
        ))

    my_rank = None
    my_points = None
    if user_id:
        rank_val = await redis.zrevrank(key, user_id)
        score_val = await redis.zscore(key, user_id)
        if rank_val is not None:
            my_rank = int(rank_val) + 1
            my_points = score_val

    return LeaderboardResponse(
        period=period,  # type: ignore[arg-type]
        entries=entries,
        my_rank=my_rank,
        my_points=my_points,
    )


async def reset_weekly_leaderboard() -> None:
    """Reset the weekly leaderboard (called every Monday)."""
    from core.redis import get_redis_pool
    redis = get_redis_pool()
    await redis.delete("leaderboard:weekly")

    # Also reset weekly_points in MongoDB
    from core.database import get_database
    db = get_database()
    await db["user_points"].update_many({}, {"$set": {"weekly_points": 0}})
    logger.info("Weekly leaderboard reset.")


async def get_user_points(user_id: UUID) -> UserPointsResponse:
    pts = await _get_or_create_user_points(user_id)
    return _points_to_response(pts)


async def get_user_badges(user_id: UUID) -> List[UserBadgeResponse]:
    user_badges = await UserBadge.find(UserBadge.user_id == user_id).to_list()
    result = []
    for ub in user_badges:
        badge = await Badge.find_one(Badge.id == ub.badge_id)
        if badge:
            result.append(UserBadgeResponse(
                id=ub.id,
                badge=BadgeResponse(
                    id=badge.id, name=badge.name, description=badge.description,
                    icon_url=badge.icon_url, category=badge.category,
                    reward_points=badge.reward_points,
                ),
                awarded_at=ub.awarded_at,
                is_new=ub.is_new,
            ))
    return result


async def list_catalog(limit: int = 50) -> List[RewardCatalogResponse]:
    items = await RewardCatalog.find(
        RewardCatalog.is_active == True  # noqa: E712
    ).limit(limit).to_list()
    return [
        RewardCatalogResponse(
            id=i.id, name=i.name, description=i.description,
            category=i.category, points_cost=i.points_cost,
            stock=i.stock, is_active=i.is_active, image_url=i.image_url,
            partner_name=i.partner_name, expires_at=i.expires_at,
        )
        for i in items
    ]


async def redeem_reward(user_id: UUID, reward_id: UUID) -> UserRewardResponse:
    """Redeem a reward if user has enough points."""
    import secrets

    reward = await RewardCatalog.find_one(
        RewardCatalog.id == reward_id,
        RewardCatalog.is_active == True,  # noqa: E712
    )
    if not reward:
        raise NotFoundError("Reward")

    user_pts = await _get_or_create_user_points(user_id)
    if user_pts.total_points < reward.points_cost:
        raise BadRequestError(
            f"Insufficient points. Need {reward.points_cost}, have {user_pts.total_points}."
        )

    # Deduct points atomically
    from core.database import get_database
    db = get_database()
    await db["user_points"].update_one(
        {"user_id": user_id},
        {"$inc": {"total_points": -reward.points_cost}},
    )

    # Decrement stock
    if reward.stock is not None:
        if reward.stock <= 0:
            raise BadRequestError("This reward is out of stock.")
        await db["reward_catalog"].update_one(
            {"_id": reward_id},
            {"$inc": {"stock": -1}},
        )

    user_reward = UserReward(
        user_id=user_id,
        reward_id=reward_id,
        points_spent=reward.points_cost,
        redemption_code=secrets.token_urlsafe(12),
    )
    await user_reward.insert()

    return UserRewardResponse(
        id=user_reward.id,
        reward_id=user_reward.reward_id,
        points_spent=user_reward.points_spent,
        redeemed_at=user_reward.redeemed_at,
        status=user_reward.status,
        redemption_code=user_reward.redemption_code,
    )


async def _get_or_create_user_points(user_id: UUID) -> UserPoints:
    pts = await UserPoints.find_one(UserPoints.user_id == user_id)
    if not pts:
        pts = UserPoints(user_id=user_id)
        await pts.insert()
    return pts


def _points_to_response(p: UserPoints) -> UserPointsResponse:
    return UserPointsResponse(
        user_id=p.user_id,
        total_points=p.total_points,
        weekly_points=p.weekly_points,
        level=p.level,
    )
