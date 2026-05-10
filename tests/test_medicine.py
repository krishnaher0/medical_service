"""
tests/test_medicine.py
Tests for medicine search, dose logging, reminders, and OCR scan polling.
"""
from __future__ import annotations

import json
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


@pytest.mark.asyncio
async def test_log_dose(client, auth_headers, test_db):
    """POST /medicine/doses logs a dose."""
    from models.medicine import Medicine
    from core.utils import encrypt_phi

    # Create a medicine
    med = Medicine(name="Metformin", generic_name="Metformin HCl", is_verified=True)
    await med.insert()

    response = await client.post("/api/v1/medicine/doses", headers=auth_headers, json={
        "medicine_id": str(med.id),
        "scheduled_at": datetime.utcnow().isoformat(),
        "status": "taken",
        "taken_at": datetime.utcnow().isoformat(),
    })
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "taken"
    assert data["medicine_id"] == str(med.id)


@pytest.mark.asyncio
async def test_create_reminder(client, auth_headers, test_db):
    """POST /medicine/reminders creates a reminder."""
    from models.medicine import Medicine

    med = Medicine(name="Aspirin", is_verified=True)
    await med.insert()

    response = await client.post("/api/v1/medicine/reminders", headers=auth_headers, json={
        "medicine_id": str(med.id),
        "medicine_name": "Aspirin",
        "dose_amount": "1 tablet",
        "frequency": "once_daily",
        "times_of_day": ["08:00"],
        "start_date": datetime.utcnow().isoformat(),
    })
    assert response.status_code == 201
    data = response.json()
    assert data["medicine_name"] == "Aspirin"
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_list_reminders(client, auth_headers, test_db):
    """GET /medicine/reminders returns active reminders."""
    from models.medicine import Medicine

    med = Medicine(name="Lisinopril", is_verified=True)
    await med.insert()

    await client.post("/api/v1/medicine/reminders", headers=auth_headers, json={
        "medicine_id": str(med.id),
        "medicine_name": "Lisinopril",
        "dose_amount": "10mg",
        "frequency": "once_daily",
        "times_of_day": ["09:00"],
        "start_date": datetime.utcnow().isoformat(),
    })

    response = await client.get("/api/v1/medicine/reminders", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) >= 1


@pytest.mark.asyncio
async def test_scan_result_not_found(client, auth_headers):
    """GET /medicine/scan/{unknown_id} returns 404."""
    response = await client.get(
        f"/api/v1/medicine/scan/{uuid4()}", headers=auth_headers
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_scan_result_from_redis(client, auth_headers, mock_redis):
    """GET /medicine/scan/{task_id} returns cached result from Redis."""
    task_id = str(uuid4())
    result = {
        "task_id": task_id,
        "status": "completed",
        "medicine_name": "Paracetamol",
        "verified": True,
        "confidence": 0.92,
        "expiry_date": "12/2025",
        "warnings": [],
        "openfda_data": {},
    }
    await mock_redis.setex(f"scan_result:{task_id}", 3600, json.dumps(result))

    # Create a scan record in DB
    from models.medicine import MedicineScan
    from tests.conftest import test_user  # noqa

    scan = MedicineScan(
        user_id=uuid4(),  # will be overridden by auth
        task_id=task_id,
        s3_key="test/key.jpg",
        status="completed",
    )
    await scan.insert()

    response = await client.get(f"/api/v1/medicine/scan/{task_id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["medicine_name"] == "Paracetamol"
    assert data["verified"] is True
    assert data["confidence"] == 0.92
