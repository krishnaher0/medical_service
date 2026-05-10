"""
workers/tasks/pattern_tasks.py
Nightly task: aggregate health patterns for all users.
"""
from __future__ import annotations

import asyncio
import logging

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="pattern_tasks.aggregate_health_patterns",
    max_retries=3,
    default_retry_delay=60,
)
def aggregate_health_patterns(self) -> dict:
    """Nightly task: run pattern analysis for every active user."""
    return asyncio.get_event_loop().run_until_complete(_async_aggregate(self))


async def _async_aggregate(task) -> dict:
    from core.database import connect_db
    from core.redis import init_redis
    from models.user import User
    from services.pattern_service import aggregate_user_health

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

    processed = 0
    errors = 0

    for user in users:
        try:
            await aggregate_user_health(user.id)
            processed += 1
        except Exception as exc:
            logger.error("Pattern aggregation failed for user %s: %s", user.id, exc)
            errors += 1

    logger.info(
        "Pattern aggregation complete: %d processed, %d errors.", processed, errors
    )
    return {"processed": processed, "errors": errors}
