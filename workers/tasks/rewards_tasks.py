"""
workers/tasks/rewards_tasks.py
Celery consumer for Redis rewards:events channel.
"""
from __future__ import annotations

import asyncio
import json
import logging

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="rewards_tasks.process_reward_event",
    max_retries=3,
    default_retry_delay=10,
    queue="rewards",
)
def process_reward_event(self, user_id: str, event_type: str, metadata: dict) -> dict:
    """Process a single reward event: add points, update leaderboard, check badges."""
    return asyncio.get_event_loop().run_until_complete(
        _async_process(self, user_id, event_type, metadata)
    )


async def _async_process(task, user_id: str, event_type: str, metadata: dict) -> dict:
    from core.database import connect_db
    from core.redis import init_redis
    from services.rewards_service import process_reward_event

    try:
        await init_redis()
    except Exception:
        pass
    try:
        await connect_db()
    except Exception:
        pass

    try:
        result = await process_reward_event(user_id, event_type, metadata)
        return {
            "user_id": user_id,
            "event_type": event_type,
            "total_points": result.total_points,
            "level": result.level,
        }
    except Exception as exc:
        logger.error("Reward processing failed for user %s: %s", user_id, exc)
        raise task.retry(exc=exc, countdown=30)


@celery_app.task(
    bind=True,
    name="rewards_tasks.subscribe_rewards_channel",
    max_retries=1,
)
def subscribe_rewards_channel(self) -> None:
    """
    Long-running task that subscribes to Redis 'rewards:events' channel
    and dispatches process_reward_event tasks for each message.
    """
    asyncio.get_event_loop().run_until_complete(_async_subscribe(self))


async def _async_subscribe(task) -> None:
    from core.redis import init_redis, get_redis_pool
    import redis.asyncio as aioredis

    try:
        await init_redis()
    except Exception:
        pass

    redis = get_redis_pool()
    pubsub = redis.pubsub()
    await pubsub.subscribe("rewards:events")

    logger.info("Subscribed to rewards:events channel.")

    async for message in pubsub.listen():
        if message["type"] != "message":
            continue
        try:
            data = json.loads(message["data"])
            process_reward_event.apply_async(
                kwargs={
                    "user_id": data["user_id"],
                    "event_type": data["event_type"],
                    "metadata": data.get("metadata", {}),
                },
                queue="rewards",
            )
        except Exception as exc:
            logger.error("Failed to dispatch reward event: %s", exc)
