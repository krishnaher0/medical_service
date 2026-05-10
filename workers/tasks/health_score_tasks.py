"""
workers/tasks/health_score_tasks.py
Nightly health score computation for all users.
"""
from __future__ import annotations

import asyncio
import logging

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="health_score_tasks.compute_health_scores",
    max_retries=3,
    default_retry_delay=60,
)
def compute_health_scores(self) -> dict:
    """Nightly task: compute health score for every active user."""
    return asyncio.get_event_loop().run_until_complete(_async_compute(self))


async def _async_compute(task) -> dict:
    from core.database import connect_db
    from core.redis import init_redis
    from models.user import User
    from services.profile_service import compute_health_score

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
            await compute_health_score(user.id)
            processed += 1
        except Exception as exc:
            logger.error("Health score computation failed for user %s: %s", user.id, exc)
            errors += 1

    logger.info("Health scores computed: %d processed, %d errors.", processed, errors)
    return {"processed": processed, "errors": errors}
