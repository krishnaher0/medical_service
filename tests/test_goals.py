"""
tests/test_goals.py
Tests for goal creation, progress update, completion, and AI suggestions.
"""
from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_create_goal(client, auth_headers):
    """POST /goals creates a custom goal."""
    response = await client.post("/api/v1/goals", headers=auth_headers, json={
        "title": "Walk 5000 Steps",
        "goal_type": "numeric",
        "category": "fitness",
        "target_value": 5000,
        "target_unit": "steps",
        "date": datetime.utcnow().isoformat(),
        "reward_points": 15,
    })
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Walk 5000 Steps"
    assert data["is_completed"] is False
    assert data["source"] == "custom"


@pytest.mark.asyncio
async def test_update_progress_completes_goal(client, auth_headers):
    """PATCH /goals/{id}/progress completes a numeric goal when target is reached."""
    # Create goal
    create_resp = await client.post("/api/v1/goals", headers=auth_headers, json={
        "title": "Drink Water",
        "goal_type": "numeric",
        "category": "hydration",
        "target_value": 8,
        "target_unit": "glasses",
        "date": datetime.utcnow().isoformat(),
        "reward_points": 10,
    })
    goal_id = create_resp.json()["id"]

    # Update progress to exactly target
    with patch("core.redis.publish_event", AsyncMock()):
        response = await client.patch(
            f"/api/v1/goals/{goal_id}/progress",
            headers=auth_headers,
            json={"value_achieved": 8.0},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["is_completed"] is True
    assert data["value_achieved"] == 8.0


@pytest.mark.asyncio
async def test_update_progress_not_complete(client, auth_headers):
    """PATCH /goals/{id}/progress does NOT complete if below target."""
    create_resp = await client.post("/api/v1/goals", headers=auth_headers, json={
        "title": "Run 5km",
        "goal_type": "numeric",
        "category": "fitness",
        "target_value": 5.0,
        "target_unit": "km",
        "date": datetime.utcnow().isoformat(),
    })
    goal_id = create_resp.json()["id"]

    response = await client.patch(
        f"/api/v1/goals/{goal_id}/progress",
        headers=auth_headers,
        json={"value_achieved": 3.0},
    )
    assert response.status_code == 200
    assert response.json()["is_completed"] is False


@pytest.mark.asyncio
async def test_boolean_goal_completion(client, auth_headers):
    """Boolean goal completes when value_achieved >= 1."""
    create_resp = await client.post("/api/v1/goals", headers=auth_headers, json={
        "title": "Take Morning Medication",
        "goal_type": "boolean",
        "category": "medication",
        "date": datetime.utcnow().isoformat(),
        "reward_points": 15,
    })
    goal_id = create_resp.json()["id"]

    with patch("core.redis.publish_event", AsyncMock()):
        response = await client.patch(
            f"/api/v1/goals/{goal_id}/progress",
            headers=auth_headers,
            json={"value_achieved": 1.0},
        )
    assert response.json()["is_completed"] is True


@pytest.mark.asyncio
async def test_list_goals_today(client, auth_headers):
    """GET /goals?date=today returns today's goals."""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    await client.post("/api/v1/goals", headers=auth_headers, json={
        "title": "Today Goal",
        "goal_type": "boolean",
        "category": "fitness",
        "date": today.isoformat(),
    })

    response = await client.get(
        f"/api/v1/goals?date={today.isoformat()}", headers=auth_headers
    )
    assert response.status_code == 200
    goals = response.json()
    assert any(g["title"] == "Today Goal" for g in goals)


@pytest.mark.asyncio
async def test_delete_goal(client, auth_headers):
    """DELETE /goals/{id} soft-deletes the goal."""
    create_resp = await client.post("/api/v1/goals", headers=auth_headers, json={
        "title": "Delete Me",
        "goal_type": "boolean",
        "category": "fitness",
        "date": datetime.utcnow().isoformat(),
    })
    goal_id = create_resp.json()["id"]

    del_resp = await client.delete(f"/api/v1/goals/{goal_id}", headers=auth_headers)
    assert del_resp.status_code == 204

    # Should not appear in list
    list_resp = await client.get("/api/v1/goals", headers=auth_headers)
    assert not any(g["id"] == goal_id for g in list_resp.json())


@pytest.mark.asyncio
async def test_suggest_goals(client, auth_headers):
    """POST /goals/suggest returns 3 suggestions without creating them."""
    with patch("services.goals_service.get_top_insights", AsyncMock(return_value=[])), \
         patch("openai.AsyncOpenAI") as mock_openai:

        mock_client = AsyncMock()
        mock_openai.return_value = mock_client
        mock_client.chat.completions.create.return_value = AsyncMock(
            choices=[AsyncMock(message=AsyncMock(content='{"suggestions": [{"title": "Walk Daily", "description": "Walk every day", "goal_type": "numeric", "category": "fitness", "target_value": 10000, "target_unit": "steps", "rationale": "Good for health"}, {"title": "Meditate", "description": "Daily meditation", "goal_type": "duration", "category": "mental_health", "target_value": 10, "target_unit": "minutes", "rationale": "Reduces stress"}, {"title": "Drink Water", "description": "Stay hydrated", "goal_type": "numeric", "category": "hydration", "target_value": 8, "target_unit": "glasses", "rationale": "Essential"}]}'))]
        )

        response = await client.post("/api/v1/goals/suggest", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()
    assert "suggestions" in data
    assert len(data["suggestions"]) <= 3

    # Verify no goals were auto-created
    list_resp = await client.get("/api/v1/goals", headers=auth_headers)
    goal_titles = [g["title"] for g in list_resp.json()]
    assert "Walk Daily" not in goal_titles
