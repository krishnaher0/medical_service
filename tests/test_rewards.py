"""
tests/test_rewards.py
Tests for rewards: points, badges, leaderboard, catalog, redemption.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_get_points_initial(client, auth_headers):
    """GET /rewards/points returns 0 points for new user."""
    response = await client.get("/api/v1/rewards/points", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_points"] == 0
    assert data["level"] == "Seed"


@pytest.mark.asyncio
async def test_process_reward_event_adds_points(test_user):
    """process_reward_event atomically adds points and updates level."""
    from services.rewards_service import process_reward_event

    with patch("core.redis.get_redis_pool") as mock_redis:
        mock_pipe = AsyncMock()
        mock_pipe.execute = AsyncMock(return_value=[None, None])
        mock_redis.return_value.pipeline.return_value = mock_pipe
        mock_redis.return_value.zincrby = AsyncMock()

        result = await process_reward_event(
            user_id=str(test_user.id),
            event_type="goal_completed",
            metadata={"points": 10},
        )

    assert result.total_points >= 10


@pytest.mark.asyncio
async def test_level_progression():
    """compute_level returns correct level for point thresholds."""
    from models.rewards import compute_level

    assert compute_level(0) == "Seed"
    assert compute_level(499) == "Seed"
    assert compute_level(500) == "Sprout"
    assert compute_level(2000) == "Bloom"
    assert compute_level(5000) == "Thrive"
    assert compute_level(12000) == "Vitality"
    assert compute_level(30000) == "Guardian"
    assert compute_level(50000) == "Guardian"


@pytest.mark.asyncio
async def test_badge_conditions_evaluation():
    """_evaluate_conditions correctly evaluates badge rules."""
    from services.rewards_service import _evaluate_conditions

    stats = {"total_points": 600, "goals_completed": 15}

    # Should pass
    assert _evaluate_conditions({"total_points": {"gte": 500}}, stats) is True
    assert _evaluate_conditions({"goals_completed": {"gte": 10}}, stats) is True

    # Should fail
    assert _evaluate_conditions({"total_points": {"gte": 1000}}, stats) is False
    assert _evaluate_conditions({"goals_completed": {"gte": 20}}, stats) is False

    # Multiple conditions — all must pass
    assert _evaluate_conditions(
        {"total_points": {"gte": 500}, "goals_completed": {"gte": 10}}, stats
    ) is True
    assert _evaluate_conditions(
        {"total_points": {"gte": 500}, "goals_completed": {"gte": 20}}, stats
    ) is False


@pytest.mark.asyncio
async def test_get_leaderboard(client, auth_headers, mock_redis):
    """GET /rewards/leaderboard returns leaderboard entries."""
    # Seed some leaderboard data
    await mock_redis.zadd("leaderboard:weekly", {"user1": 100, "user2": 200})

    response = await client.get(
        "/api/v1/rewards/leaderboard?period=weekly", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["period"] == "weekly"
    assert len(data["entries"]) >= 1
    # Entries should be sorted by score descending
    if len(data["entries"]) > 1:
        assert data["entries"][0]["points"] >= data["entries"][1]["points"]


@pytest.mark.asyncio
async def test_redeem_reward_insufficient_points(client, auth_headers, test_db):
    """Redeeming a reward with insufficient points returns 400."""
    from models.rewards import RewardCatalog

    reward = RewardCatalog(
        name="Coffee Voucher",
        description="Free coffee",
        category="voucher",
        points_cost=1000,
        is_active=True,
    )
    await reward.insert()

    response = await client.post("/api/v1/rewards/redeem", headers=auth_headers, json={
        "reward_id": str(reward.id),
    })
    assert response.status_code == 400
    assert "Insufficient points" in response.json()["detail"]


@pytest.mark.asyncio
async def test_list_catalog(client, auth_headers, test_db):
    """GET /rewards/catalog returns active rewards."""
    from models.rewards import RewardCatalog

    reward = RewardCatalog(
        name="Health Checkup",
        description="Free health checkup",
        category="service",
        points_cost=500,
        is_active=True,
    )
    await reward.insert()

    response = await client.get("/api/v1/rewards/catalog", headers=auth_headers)
    assert response.status_code == 200
    catalog = response.json()
    assert any(r["name"] == "Health Checkup" for r in catalog)
