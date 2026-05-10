"""
workers/tasks/notification_tasks.py
Celery tasks for FCM push and SMS delivery.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, Optional
from uuid import UUID

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="notification_tasks.fcm_push",
    max_retries=3,
    default_retry_delay=30,
    queue="notifications",
)
def fcm_push(
    self,
    user_id: str,
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
) -> bool:
    """Send FCM push notification to a user."""
    return asyncio.get_event_loop().run_until_complete(
        _async_fcm_push(self, user_id, title, body, data or {})
    )


async def _async_fcm_push(task, user_id: str, title: str, body: str, data: dict) -> bool:
    from core.database import connect_db
    from core.redis import init_redis
    from services.notification_service import send_push_notification

    try:
        await init_redis()
    except Exception:
        pass
    try:
        await connect_db()
    except Exception:
        pass

    try:
        return await send_push_notification(UUID(user_id), title, body, data)
    except Exception as exc:
        logger.error("FCM push task failed for user %s: %s", user_id, exc)
        raise task.retry(exc=exc, countdown=60)


@celery_app.task(
    bind=True,
    name="notification_tasks.sms_send",
    max_retries=3,
    default_retry_delay=30,
    queue="notifications",
)
def sms_send(self, to: str, body: str) -> bool:
    """Send an SMS via Twilio."""
    return asyncio.get_event_loop().run_until_complete(
        _async_sms_send(self, to, body)
    )


async def _async_sms_send(task, to: str, body: str) -> bool:
    from services.notification_service import send_sms

    try:
        return await send_sms(to, body)
    except Exception as exc:
        logger.error("SMS task failed to %s: %s", to, exc)
        raise task.retry(exc=exc, countdown=60)
