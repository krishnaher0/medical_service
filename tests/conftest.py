"""
tests/conftest.py
Pytest fixtures: async test client, in-memory MongoDB, mock Redis, mock user.
"""
from __future__ import annotations

import asyncio
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

# ── Event loop ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def event_loop():
    """Use a single event loop for the entire test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ── Environment setup ──────────────────────────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def set_test_env(monkeypatch_session):
    """Set required environment variables for tests."""
    import os
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization

    # Generate RSA key pair for tests
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()

    monkeypatch_session.setenv("JWT_PRIVATE_KEY", private_pem.replace("\n", "\\n"))
    monkeypatch_session.setenv("JWT_PUBLIC_KEY", public_pem.replace("\n", "\\n"))
    monkeypatch_session.setenv("APP_SECRET_KEY", "test-secret-key-32-chars-minimum!!")
    monkeypatch_session.setenv("PHI_ENCRYPTION_KEY", "a" * 64)
    monkeypatch_session.setenv("MONGODB_URL", "mongodb://localhost:27017")
    monkeypatch_session.setenv("MONGODB_DB_NAME", "medical_app_test")
    monkeypatch_session.setenv("REDIS_URL", "redis://localhost:6379/15")


@pytest.fixture(scope="session")
def monkeypatch_session():
    """Session-scoped monkeypatch."""
    from _pytest.monkeypatch import MonkeyPatch
    mp = MonkeyPatch()
    yield mp
    mp.undo()


# ── Mock Redis ─────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def mock_redis():
    """Replace Redis with fakeredis for all tests."""
    import fakeredis.aioredis as fakeredis

    fake = fakeredis.FakeRedis(decode_responses=True)

    with patch("core.redis._redis_pool", fake):
        yield fake


# ── Mock MongoDB (mongomock) ───────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="session")
async def test_db():
    """Initialise Beanie with mongomock for tests."""
    from mongomock_motor import AsyncMongoMockClient
    from beanie import init_beanie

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

    client = AsyncMongoMockClient()
    db = client["medical_app_test"]

    await init_beanie(
        database=db,
        document_models=[
            User, UserSession, OAuthAccount, OTPCode, ConsentLog,
            HealthProfile, HealthCondition, VitalLog, HealthScore,
            DiseaseEpisode, ActivityLog, DonationRecord, HealthInsight,
            Medicine, MedicineScan, DoseLog, Reminder,
            Ambulance, AmbulanceLocation, EmergencyRequest,
            BloodBank, BloodInventory, BloodRequest, DonorProfile,
            HealthReport, ReportVote,
            AltTreatment, SymptomTreatmentMap,
            GoalTemplate, Goal, GoalCompletion,
            UserPoints, Badge, UserBadge, RewardCatalog, UserReward,
            ChatSession, ChatMessage, CheckIn,
        ],
    )
    yield db


# ── Test App & Client ──────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(test_db) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP test client with mocked DB and Redis."""
    from main import create_app

    with patch("core.database.connect_db", AsyncMock()), \
         patch("core.database.disconnect_db", AsyncMock()), \
         patch("core.redis.init_redis", AsyncMock()), \
         patch("core.redis.close_redis", AsyncMock()):

        app = create_app()
        async with LifespanManager(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as ac:
                yield ac


# ── Mock User & Auth Token ─────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def test_user(test_db):
    """Create a test user in the mock DB."""
    from models.user import User
    from core.utils import encrypt_phi
    from core.security import hash_password

    user = User(
        full_name=encrypt_phi("Test User"),
        email=encrypt_phi("test@example.com"),
        hashed_password=hash_password("TestPass123!"),
        role="patient",
        is_email_verified=True,
    )
    await user.insert()
    yield user
    await user.delete()


@pytest.fixture
def auth_headers(test_user):
    """Return Authorization headers for the test user."""
    from core.security import create_access_token

    token = create_access_token(subject=test_user.id, role=test_user.role)
    return {"Authorization": f"Bearer {token}"}
