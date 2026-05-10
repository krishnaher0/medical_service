"""
workers/tasks/goals_tasks.py
Nightly goal generation and daily summary push notifications.
"""
from __future__ import annotations

import asyncio
import logging

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="goals_tasks.generate_daily_goals",
    max_retries=3,
    default_retry_delay=60,
)
def generate_daily_goals(self) -> dict:
    """Midnight task: generate daily goals for all active users."""
    return asyncio.get_event_loop().run_until_complete(_async_generate_goals(self))


async def _async_generate_goals(task) -> dict:
    from core.database import connect_db
    from core.redis import init_redis
    from models.user import User
    from services.goals_service import generate_daily_goals_for_user

    try:
        await init_redis()
    except Exception:
        pass
    try:
        await connect_db()
    except Exception:
        pass

    users = await User.find(
        User.is_deleted == False,  # noqa: E712
        User.is_suspended == False,  # noqa: E712
    ).to_list()

    total_created = 0
    for user in users:
        try:
            count = await generate_daily_goals_for_user(user.id)
            total_created += count
        except Exception as exc:
            logger.error("Goal generation failed for user %s: %s", user.id, exc)

    logger.info("Daily goals generated: %d total across %d users.", total_created, len(users))
    return {"users_processed": len(users), "goals_created": total_created}


@celery_app.task(
    bind=True,
    name="goals_tasks.send_daily_summary",
    max_retries=3,
    default_retry_delay=60,
)
def send_daily_summary(self) -> dict:
    """Send daily goal summary push notification to each user."""
    return asyncio.get_event_loop().run_until_complete(_async_send_summaries(self))


async def _async_send_summaries(task) -> dict:
    from datetime import datetime, timedelta
    from core.database import connect_db
    from core.redis import init_redis
    from models.user import User
    from models.goals import Goal
    from services.notification_service import send_push_notification

    try:
        await init_redis()
    except Exception:
        pass
    try:
        await connect_db()
    except Exception:
        pass

    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    users = await User.find(User.is_deleted == False).to_list()  # noqa: E712

    sent = 0
    for user in users:
        try:
            goals = await Goal.find(
                Goal.user_id == user.id,
                Goal.date >= today,
                Goal.date < today + timedelta(days=1),
                Goal.is_deleted == False,  # noqa: E712
            ).to_list()

            if not goals:
                continue

            completed = sum(1 for g in goals if g.is_completed)
            total = len(goals)

            await send_push_notification(
                user_id=user.id,
                title="Daily Health Summary",
                body=f"You completed {completed}/{total} goals today. Keep it up!",
                data={"type": "daily_summary", "completed": completed, "total": total},
            )
            sent += 1
        except Exception as exc:
            logger.error("Summary push failed for user %s: %s", user.id, exc)

    return {"summaries_sent": sent}
