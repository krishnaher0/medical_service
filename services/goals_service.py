"""
services/goals_service.py
Goal generation, completion validation, AI suggestions, chat-based creation.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from core.exceptions import BadRequestError, NotFoundError
from models.goals import Goal, GoalCompletion, GoalTemplate
from schemas.goals import (
    GoalCreate,
    GoalResponse,
    GoalSuggestion,
    GoalSuggestionsResponse,
    GoalUpdateProgress,
)

logger = logging.getLogger(__name__)


async def create_goal(user_id: UUID, data: GoalCreate) -> GoalResponse:
    """Create a custom goal for a user."""
    goal = Goal(
        user_id=user_id,
        title=data.title,
        description=data.description,
        goal_type=data.goal_type,
        category=data.category,
        target_value=data.target_value,
        target_unit=data.target_unit,
        date=data.date,
        is_recurring=data.is_recurring,
        recurrence=data.recurrence,
        reward_points=data.reward_points,
        source="custom",
    )
    await goal.insert()
    return _goal_to_response(goal)


async def list_goals(
    user_id: UUID,
    date: Optional[datetime] = None,
    completed_only: bool = False,
    limit: int = 50,
) -> List[GoalResponse]:
    """List goals for a user, optionally filtered by date."""
    query = Goal.find(
        Goal.user_id == user_id,
        Goal.is_deleted == False,  # noqa: E712
    )
    if date:
        day_start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        query = query.find(Goal.date >= day_start, Goal.date < day_end)
    if completed_only:
        query = query.find(Goal.is_completed == True)  # noqa: E712

    goals = await query.sort(-Goal.date).limit(limit).to_list()
    return [_goal_to_response(g) for g in goals]


async def update_progress(
    user_id: UUID,
    goal_id: UUID,
    data: GoalUpdateProgress,
) -> GoalResponse:
    """Update goal progress and complete if target reached."""
    goal = await Goal.find_one(
        Goal.id == goal_id,
        Goal.user_id == user_id,
        Goal.is_deleted == False,  # noqa: E712
    )
    if not goal:
        raise NotFoundError("Goal")

    goal.value_achieved = data.value_achieved
    if data.evidence:
        goal.evidence = data.evidence

    # Validate completion
    completed = _validate_completion(goal)
    if completed and not goal.is_completed:
        goal.is_completed = True
        goal.completed_at = datetime.utcnow()

        # Record completion
        completion = GoalCompletion(
            user_id=user_id,
            goal_id=goal_id,
            points_awarded=goal.reward_points,
            evidence=data.evidence,
        )
        await completion.insert()

        # Publish reward event
        from core.redis import publish_event
        await publish_event("rewards:events", json.dumps({
            "user_id": str(user_id),
            "event_type": "goal_completed",
            "metadata": {
                "goal_id": str(goal_id),
                "goal_type": goal.goal_type,
                "points": goal.reward_points,
            },
        }))

        logger.info("Goal %s completed by user %s (+%d pts)", goal_id, user_id, goal.reward_points)

    await goal.save()
    return _goal_to_response(goal)


def _validate_completion(goal: Goal) -> bool:
    """Validate whether a goal should be marked complete."""
    if goal.goal_type == "boolean":
        return goal.value_achieved is not None and goal.value_achieved >= 1

    if goal.goal_type in ("numeric", "duration"):
        if goal.target_value is None:
            return False
        return (goal.value_achieved or 0) >= goal.target_value

    if goal.goal_type == "streak":
        return (goal.value_achieved or 0) >= (goal.target_value or 1)

    if goal.goal_type == "composite":
        # All sub-goals must be completed
        return goal.value_achieved is not None and goal.value_achieved >= 1

    return False


async def delete_goal(user_id: UUID, goal_id: UUID) -> None:
    """Soft-delete a goal."""
    goal = await Goal.find_one(Goal.id == goal_id, Goal.user_id == user_id)
    if not goal:
        raise NotFoundError("Goal")
    goal.is_deleted = True
    goal.deleted_at = datetime.utcnow()
    await goal.save()


async def suggest_goals(user_id: UUID) -> GoalSuggestionsResponse:
    """
    Generate 3 personalised goal suggestions using pattern insights + OpenAI.
    Does NOT auto-create goals.
    """
    from openai import AsyncOpenAI
    from core.config import settings
    from services.pattern_service import get_top_insights

    insights = await get_top_insights(user_id, limit=3)
    insight_text = "\n".join(
        f"- {i['title']}: {i['body'][:100]}" for i in insights
    ) if insights else "No specific health patterns detected."

    prompt = (
        f"Based on these health insights for a user:\n{insight_text}\n\n"
        f"Suggest exactly 3 personalised health goals. "
        f"For each goal provide: title, description, goal_type (boolean/numeric/duration/streak), "
        f"category (fitness/nutrition/medication/mental_health/sleep/hydration/monitoring), "
        f"target_value (number or null), target_unit (string or null), rationale (1 sentence).\n"
        f"Respond as a JSON array of 3 objects."
    )

    try:
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        response = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are a health coach. Respond only with valid JSON."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=600,
            temperature=0.8,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content.strip()
        data = json.loads(raw)
        suggestions_raw = data if isinstance(data, list) else data.get("suggestions", data.get("goals", []))

        suggestions = []
        for s in suggestions_raw[:3]:
            suggestions.append(GoalSuggestion(
                title=s.get("title", "Health Goal"),
                description=s.get("description", ""),
                goal_type=s.get("goal_type", "boolean"),
                category=s.get("category", "fitness"),
                target_value=s.get("target_value"),
                target_unit=s.get("target_unit"),
                rationale=s.get("rationale", ""),
            ))

        return GoalSuggestionsResponse(suggestions=suggestions)

    except Exception as exc:
        logger.error("Goal suggestion failed: %s", exc)
        # Return default suggestions on failure
        return GoalSuggestionsResponse(suggestions=[
            GoalSuggestion(title="Walk 10,000 Steps", description="Daily step goal",
                           goal_type="numeric", category="fitness",
                           target_value=10000, target_unit="steps",
                           rationale="Regular walking improves cardiovascular health."),
            GoalSuggestion(title="Drink 8 Glasses of Water", description="Stay hydrated",
                           goal_type="numeric", category="hydration",
                           target_value=8, target_unit="glasses",
                           rationale="Proper hydration supports all body functions."),
            GoalSuggestion(title="Meditate 10 Minutes", description="Daily mindfulness",
                           goal_type="duration", category="mental_health",
                           target_value=10, target_unit="minutes",
                           rationale="Meditation reduces stress and improves focus."),
        ])


async def create_from_chat(user_id: UUID, message: str) -> Optional[Goal]:
    """
    Create a goal from a chat message (called when intent == 'goal_setting').
    Extracts goal details from the message using simple heuristics.
    """
    # Simple heuristic: create a boolean goal from the message
    goal = Goal(
        user_id=user_id,
        title=message[:100],
        goal_type="boolean",
        category="general",
        date=datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0),
        source="chat",
        reward_points=10,
    )
    await goal.insert()
    return goal


async def generate_daily_goals_for_user(user_id: UUID) -> int:
    """
    Copy all active recurring goals for a user, reset completion, set date=today.
    Returns number of goals created.
    """
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    # Check if today's goals already exist
    existing = await Goal.find(
        Goal.user_id == user_id,
        Goal.date >= today,
        Goal.date < today + timedelta(days=1),
    ).count()

    if existing > 0:
        return 0  # Already generated

    # Find recurring goals from yesterday or templates
    templates = await GoalTemplate.find(
        GoalTemplate.is_active == True,  # noqa: E712
        GoalTemplate.is_recurring == True,
    ).to_list()

    created = 0
    for template in templates:
        goal = Goal(
            user_id=user_id,
            template_id=template.id,
            title=template.title,
            description=template.description,
            goal_type=template.goal_type,
            category=template.category,
            target_value=template.target_value,
            target_unit=template.target_unit,
            date=today,
            is_recurring=True,
            recurrence=template.recurrence,
            reward_points=template.reward_points,
            source="template",
        )
        await goal.insert()
        created += 1

    return created


def _goal_to_response(g: Goal) -> GoalResponse:
    return GoalResponse(
        id=g.id, user_id=g.user_id, template_id=g.template_id,
        title=g.title, description=g.description, goal_type=g.goal_type,
        category=g.category, target_value=g.target_value, target_unit=g.target_unit,
        value_achieved=g.value_achieved, is_completed=g.is_completed,
        completed_at=g.completed_at, date=g.date, is_recurring=g.is_recurring,
        recurrence=g.recurrence, reward_points=g.reward_points,
        streak_count=g.streak_count, source=g.source, created_at=g.created_at,
    )
