"""
core/database.py
Motor async client + Beanie ODM initialisation.
All Beanie Document models are registered here so indexes are created on startup.
"""
from __future__ import annotations

import logging
from typing import Optional

from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from core.config import settings

logger = logging.getLogger(__name__)

# Module-level client — initialised once during lifespan startup
_motor_client: Optional[AsyncIOMotorClient] = None  # type: ignore[type-arg]
_database: Optional[AsyncIOMotorDatabase] = None  # type: ignore[type-arg]


async def connect_db() -> None:
    """
    Create the Motor client and initialise Beanie with all Document models.
    Called once from the FastAPI lifespan context manager.
    """
    global _motor_client, _database

    logger.info("Connecting to MongoDB at %s …", settings.MONGODB_URL)

    _motor_client = AsyncIOMotorClient(
        settings.MONGODB_URL,
        serverSelectionTimeoutMS=5_000,
        connectTimeoutMS=5_000,
        socketTimeoutMS=30_000,
        maxPoolSize=50,
        minPoolSize=5,
    )
    _database = _motor_client[settings.MONGODB_DB_NAME]

    # Import all Document models — order matters for forward references
    from models.user import User, UserSession, OAuthAccount, OTPCode, ConsentLog
    from models.health_profile import HealthProfile, HealthCondition, VitalLog, HealthScore
    from models.health_history import DiseaseEpisode, ActivityLog, DonationRecord, HealthInsight
    from models.medicine import Medicine, MedicineScan, DoseLog, Reminder
    from models.ambulance import Ambulance, AmbulanceLocation, EmergencyRequest
    from models.blood_bank import BloodBank, BloodInventory, BloodRequest, DonorProfile
    from models.report import HealthReport, ReportVote
    from models.alt_treatment import AltTreatment, SymptomTreatmentMap
    from models.goals import GoalTemplate, Goal, GoalCompletion
    from models.rewards import UserPoints, Badge, UserBadge, RewardCatalog, UserReward
    from models.chat import ChatSession, ChatMessage, CheckIn

    document_models = [
        # Auth / User
        User, UserSession, OAuthAccount, OTPCode, ConsentLog,
        # Health
        HealthProfile, HealthCondition, VitalLog, HealthScore,
        # History
        DiseaseEpisode, ActivityLog, DonationRecord, HealthInsight,
        # Medicine
        Medicine, MedicineScan, DoseLog, Reminder,
        # Ambulance
        Ambulance, AmbulanceLocation, EmergencyRequest,
        # Blood Bank
        BloodBank, BloodInventory, BloodRequest, DonorProfile,
        # Reports
        HealthReport, ReportVote,
        # Alt Treatment
        AltTreatment, SymptomTreatmentMap,
        # Goals
        GoalTemplate, Goal, GoalCompletion,
        # Rewards
        UserPoints, Badge, UserBadge, RewardCatalog, UserReward,
        # Chat
        ChatSession, ChatMessage, CheckIn,
    ]

    await init_beanie(
        database=_database,
        document_models=document_models,  # type: ignore[arg-type]
    )

    logger.info(
        "Beanie initialised with %d document models on database '%s'.",
        len(document_models),
        settings.MONGODB_DB_NAME,
    )


async def disconnect_db() -> None:
    """Close the Motor client. Called from lifespan shutdown."""
    global _motor_client
    if _motor_client is not None:
        _motor_client.close()
        logger.info("MongoDB connection closed.")


def get_database() -> AsyncIOMotorDatabase:  # type: ignore[type-arg]
    """Return the active Motor database instance."""
    if _database is None:
        raise RuntimeError("Database not initialised. Call connect_db() first.")
    return _database


def get_motor_client() -> AsyncIOMotorClient:  # type: ignore[type-arg]
    """Return the raw Motor client (for transactions, etc.)."""
    if _motor_client is None:
        raise RuntimeError("Motor client not initialised. Call connect_db() first.")
    return _motor_client
