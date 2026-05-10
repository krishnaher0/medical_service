"""
workers/celery_app.py
Celery application factory + Beat schedule.
"""
from __future__ import annotations

import os

from celery import Celery
from celery.schedules import crontab

# ── Read config from environment (same as core/config.py) ─────────────────────
BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

# ── Celery app ─────────────────────────────────────────────────────────────────
celery_app = Celery(
    "medical_app",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
    include=[
        "workers.tasks.ocr_tasks",
        "workers.tasks.reminder_tasks",
        "workers.tasks.pattern_tasks",
        "workers.tasks.goals_tasks",
        "workers.tasks.rewards_tasks",
        "workers.tasks.notification_tasks",
        "workers.tasks.health_score_tasks",
    ],
)

# ── Celery configuration ───────────────────────────────────────────────────────
celery_app.conf.update(
    # Serialisation
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Task behaviour
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Result expiry
    result_expires=3600,
    # Retry settings
    task_default_retry_delay=30,
    task_max_retries=3,
    # Queues
    task_default_queue="default",
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "ocr": {"exchange": "ocr", "routing_key": "ocr"},
        "notifications": {"exchange": "notifications", "routing_key": "notifications"},
        "rewards": {"exchange": "rewards", "routing_key": "rewards"},
    },
    task_routes={
        "ocr_tasks.*": {"queue": "ocr"},
        "notification_tasks.*": {"queue": "notifications"},
        "rewards_tasks.*": {"queue": "rewards"},
    },
)

# ── Celery Beat Schedule ───────────────────────────────────────────────────────
celery_app.conf.beat_schedule = {
    # ── Every minute: check medicine reminders ─────────────────────────────────
    "check-due-reminders": {
        "task": "reminder_tasks.check_due_reminders",
        "schedule": 60.0,  # every 60 seconds
        "options": {"queue": "default"},
    },

    # ── Nightly at 00:00 UTC: generate daily goals ─────────────────────────────
    "generate-daily-goals": {
        "task": "goals_tasks.generate_daily_goals",
        "schedule": crontab(hour=0, minute=0),
        "options": {"queue": "default"},
    },

    # ── Nightly at 00:30 UTC: compute health scores ────────────────────────────
    "compute-health-scores": {
        "task": "health_score_tasks.compute_health_scores",
        "schedule": crontab(hour=0, minute=30),
        "options": {"queue": "default"},
    },

    # ── Nightly at 01:00 UTC: aggregate health patterns ───────────────────────
    "aggregate-health-patterns": {
        "task": "pattern_tasks.aggregate_health_patterns",
        "schedule": crontab(hour=1, minute=0),
        "options": {"queue": "default"},
    },

    # ── Every Monday at 00:00 UTC: reset weekly leaderboard ───────────────────
    "reset-weekly-leaderboard": {
        "task": "rewards_tasks.reset_weekly_leaderboard_task",
        "schedule": crontab(hour=0, minute=0, day_of_week="monday"),
        "options": {"queue": "rewards"},
    },

    # ── Nightly at 20:00 UTC: send daily summary push ─────────────────────────
    "send-daily-summary": {
        "task": "goals_tasks.send_daily_summary",
        "schedule": crontab(hour=20, minute=0),
        "options": {"queue": "notifications"},
    },
}

# ── Register the weekly leaderboard reset as a task ───────────────────────────

@celery_app.task(
    bind=True,
    name="rewards_tasks.reset_weekly_leaderboard_task",
    max_retries=3,
    default_retry_delay=60,
)
def reset_weekly_leaderboard_task(self) -> dict:
    """Monday midnight: reset weekly leaderboard and points."""
    import asyncio

    async def _reset():
        from core.database import connect_db
        from core.redis import init_redis
        from services.rewards_service import reset_weekly_leaderboard

        try:
            await init_redis()
        except Exception:
            pass
        try:
            await connect_db()
        except Exception:
            pass

        await reset_weekly_leaderboard()
        return {"status": "weekly leaderboard reset"}

    return asyncio.get_event_loop().run_until_complete(_reset())
