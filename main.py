"""
main.py
FastAPI application entry point.
Configures lifespan (startup/shutdown), middleware, routers, and health check.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from core.config import configure_logging, settings
from core.database import connect_db, disconnect_db
from core.redis import close_redis, init_redis

configure_logging()
logger = logging.getLogger(__name__)


# ── Lifespan ───────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage startup and shutdown of shared resources."""
    logger.info("Starting %s [%s] …", settings.APP_NAME, settings.APP_ENV)

    # Startup
    await init_redis()
    await connect_db()
    await _seed_goal_templates()

    logger.info("%s is ready.", settings.APP_NAME)
    yield

    # Shutdown
    logger.info("Shutting down %s …", settings.APP_NAME)
    await disconnect_db()
    await close_redis()
    logger.info("Shutdown complete.")


async def _seed_goal_templates() -> None:
    """Seed GoalTemplate collection with default templates if empty."""
    from models.goals import GoalTemplate

    count = await GoalTemplate.find().count()
    if count >= 10:
        return

    templates = [
        GoalTemplate(title="Walk 10,000 Steps", description="Reach 10,000 steps today",
                     goal_type="numeric", category="fitness", target_value=10000,
                     target_unit="steps", reward_points=20),
        GoalTemplate(title="Drink 8 Glasses of Water", description="Stay hydrated",
                     goal_type="numeric", category="hydration", target_value=8,
                     target_unit="glasses", reward_points=10),
        GoalTemplate(title="Take Morning Medication", description="Take prescribed morning dose",
                     goal_type="boolean", category="medication", reward_points=15),
        GoalTemplate(title="30-Minute Exercise", description="Exercise for at least 30 minutes",
                     goal_type="duration", category="fitness", target_value=30,
                     target_unit="minutes", reward_points=25),
        GoalTemplate(title="Log Blood Pressure", description="Record your blood pressure reading",
                     goal_type="boolean", category="monitoring", reward_points=10),
        GoalTemplate(title="Meditate for 10 Minutes", description="Practice mindfulness",
                     goal_type="duration", category="mental_health", target_value=10,
                     target_unit="minutes", reward_points=15),
        GoalTemplate(title="Sleep 7-8 Hours", description="Get adequate sleep tonight",
                     goal_type="numeric", category="sleep", target_value=7.5,
                     target_unit="hours", reward_points=20),
        GoalTemplate(title="Eat 5 Servings of Vegetables", description="Eat healthy today",
                     goal_type="numeric", category="nutrition", target_value=5,
                     target_unit="servings", reward_points=15),
        GoalTemplate(title="Log Blood Glucose", description="Record fasting blood glucose",
                     goal_type="boolean", category="monitoring", reward_points=10),
        GoalTemplate(title="7-Day Medication Streak", description="Take medication 7 days in a row",
                     goal_type="streak", category="medication", target_value=7,
                     target_unit="days", reward_points=50, is_recurring=False),
    ]

    for t in templates:
        await t.insert()

    logger.info("Seeded %d goal templates.", len(templates))


# ── Application factory ────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Production-ready medical application backend.",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        default_response_class=ORJSONResponse,
        lifespan=lifespan,
    )

    # ── CORS ───────────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ────────────────────────────────────────────────────────────────
    from api.router import api_router
    app.include_router(api_router)

    # ── WebSocket routes ───────────────────────────────────────────────────────
    from ws_handlers.ambulance_ws import router as ws_router
    app.include_router(ws_router)

    # ── Health check ───────────────────────────────────────────────────────────
    @app.get("/health", tags=["Health"], include_in_schema=False)
    async def health_check() -> dict:
        return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}

    return app


app = create_app()
