"""
tests/test_profile.py
Tests for health profile, conditions, vitals, and health score endpoints.
"""
from __future__ import annotations

from datetime import datetime

import pytest


@pytest.mark.asyncio
async def test_get_profile_creates_if_missing(client, auth_headers):
    """GET /profile creates a profile if none exists."""
    response = await client.get("/api/v1/profile", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "id" in data
    assert "user_id" in data


@pytest.mark.asyncio
async def test_update_profile(client, auth_headers):
    """PUT /profile updates height, weight, and computes BMI."""
    response = await client.put("/api/v1/profile", headers=auth_headers, json={
        "height_cm": 175.0,
        "weight_kg": 70.0,
        "gender": "male",
        "smoking_status": "never",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["height_cm"] == 175.0
    assert data["weight_kg"] == 70.0
    assert data["bmi"] is not None
    assert abs(data["bmi"] - 22.9) < 0.5  # BMI = 70 / (1.75^2)


@pytest.mark.asyncio
async def test_add_and_list_conditions(client, auth_headers):
    """POST and GET /profile/conditions."""
    # Add condition
    add_resp = await client.post("/api/v1/profile/conditions", headers=auth_headers, json={
        "condition_name": "Type 2 Diabetes",
        "severity": "moderate",
        "icd10_code": "E11",
    })
    assert add_resp.status_code == 201
    condition_id = add_resp.json()["id"]

    # List conditions
    list_resp = await client.get("/api/v1/profile/conditions", headers=auth_headers)
    assert list_resp.status_code == 200
    conditions = list_resp.json()
    assert any(c["id"] == condition_id for c in conditions)


@pytest.mark.asyncio
async def test_delete_condition(client, auth_headers):
    """DELETE /profile/conditions/{id} soft-deletes the condition."""
    add_resp = await client.post("/api/v1/profile/conditions", headers=auth_headers, json={
        "condition_name": "Hypertension",
    })
    condition_id = add_resp.json()["id"]

    del_resp = await client.delete(
        f"/api/v1/profile/conditions/{condition_id}", headers=auth_headers
    )
    assert del_resp.status_code == 204

    # Should not appear in list
    list_resp = await client.get("/api/v1/profile/conditions", headers=auth_headers)
    assert not any(c["id"] == condition_id for c in list_resp.json())


@pytest.mark.asyncio
async def test_log_vital(client, auth_headers):
    """POST /profile/vitals logs a vital sign."""
    response = await client.post("/api/v1/profile/vitals", headers=auth_headers, json={
        "vital_type": "heart_rate",
        "value": 72.0,
        "unit": "bpm",
        "recorded_at": datetime.utcnow().isoformat(),
        "source": "manual",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["vital_type"] == "heart_rate"
    assert data["value"] == 72.0


@pytest.mark.asyncio
async def test_list_vitals_filtered(client, auth_headers):
    """GET /profile/vitals?vital_type=heart_rate returns only that type."""
    # Log two different vital types
    for vtype, val in [("heart_rate", 75.0), ("blood_glucose", 95.0)]:
        await client.post("/api/v1/profile/vitals", headers=auth_headers, json={
            "vital_type": vtype,
            "value": val,
            "unit": "unit",
            "recorded_at": datetime.utcnow().isoformat(),
        })

    response = await client.get(
        "/api/v1/profile/vitals?vital_type=heart_rate", headers=auth_headers
    )
    assert response.status_code == 200
    vitals = response.json()
    assert all(v["vital_type"] == "heart_rate" for v in vitals)


@pytest.mark.asyncio
async def test_get_health_score(client, auth_headers):
    """GET /profile/health-score returns a score between 0 and 100."""
    response = await client.get(
        "/api/v1/profile/health-score?recompute=true", headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert 0 <= data["score"] <= 100
    assert "components" in data


@pytest.mark.asyncio
async def test_fhir_export(client, auth_headers):
    """GET /profile/fhir-export returns a FHIR Bundle."""
    response = await client.get("/api/v1/profile/fhir-export", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["resourceType"] == "Bundle"
    assert "entry" in data
