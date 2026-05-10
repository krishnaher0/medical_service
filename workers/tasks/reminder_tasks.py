"""
workers/tasks/reminder_tasks.py
Medicine reminder tasks: check due reminders every minute, send FCM.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="reminder_tasks.check_due_reminders",
    max_retries=3,
    default_retry_delay=30,
)
def check_due_reminders(self) -> dict:
    """
    Every minute: query reminders due in the next 2 minutes and enqueue FCM tasks.
    """
    return asyncio.get_event_loop().run_until_complete(_async_check(self))


async def _async_check(task) -> dict:
    from core.database import connect_db
    from core.redis import init_redis
    from models.medicine import Reminder

    try:
        await init_redis()
    except Exception:
        pass
    try:
        await connect_db()
    except Exception:
        pass

    now = datetime.utcnow()
    window_end = now + timedelta(minutes=2)

    due_reminders = await Reminder.find(
        Reminder.is_active == True,  # noqa: E712
        Reminder.is_deleted == False,  # noqa: E712
        Reminder.next_due_at >= now,
        Reminder.next_due_at <= window_end,
    ).to_list()

    enqueued = 0
    for reminder in due_reminders:
        from workers.tasks.notification_tasks import fcm_push
        fcm_push.apply_async(
            kwargs={
                "user_id": str(reminder.user_id),
                "title": "Medicine Reminder",
                "body": f"Time to take {reminder.dose_amount} of {reminder.medicine_name}",
                "data": {
                    "type": "medicine_reminder",
                    "reminder_id": str(reminder.id),
                    "medicine_name": reminder.medicine_name,
                },
            },
            queue="notifications",
        )
        enqueued += 1

        # Advance next_due_at
        await _advance_next_due(reminder)

    logger.info("Reminder check: %d reminders enqueued.", enqueued)
    return {"enqueued": enqueued}


async def _advance_next_due(reminder) -> None:
    """Advance the next_due_at timestamp based on frequency."""
    from datetime import timedelta

    freq_delta = {
        "once_daily": timedelta(days=1),
        "twice_daily": timedelta(hours=12),
        "three_times_daily": timedelta(hours=8),
        "every_x_hours": timedelta(hours=6),
        "as_needed": None,
    }

    delta = freq_delta.get(reminder.frequency)
    if delta and reminder.next_due_at:
        reminder.next_due_at = reminder.next_due_at + delta
        # Deactivate if past end_date
        if reminder.end_date and reminder.next_due_at > reminder.end_date:
            reminder.is_active = False
        await reminder.save()
