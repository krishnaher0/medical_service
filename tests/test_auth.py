"""
tests/test_auth.py
Tests for authentication endpoints: register, login, OTP, refresh, logout.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_register_success(client):
    """New user registration returns 201 with user data."""
    response = await client.post("/api/v1/auth/register", json={
        "full_name": "Alice Smith",
        "email": "alice@example.com",
        "password": "SecurePass123!",
        "role": "patient",
    })
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "alice@example.com"
    assert data["role"] == "patient"
    assert "id" in data


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    """Registering with an existing email returns 409."""
    payload = {
        "full_name": "Bob Jones",
        "email": "bob@example.com",
        "password": "SecurePass123!",
    }
    await client.post("/api/v1/auth/register", json=payload)
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_register_no_contact_fails(client):
    """Registration without email or phone returns 422."""
    response = await client.post("/api/v1/auth/register", json={
        "full_name": "No Contact",
        "password": "SecurePass123!",
    })
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client):
    """Valid credentials return access and refresh tokens."""
    # Register first
    await client.post("/api/v1/auth/register", json={
        "full_name": "Login User",
        "email": "loginuser@example.com",
        "password": "LoginPass123!",
    })

    response = await client.post("/api/v1/auth/login", json={
        "email": "loginuser@example.com",
        "password": "LoginPass123!",
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client):
    """Wrong password returns 401."""
    await client.post("/api/v1/auth/register", json={
        "full_name": "Wrong Pass",
        "email": "wrongpass@example.com",
        "password": "CorrectPass123!",
    })
    response = await client.post("/api/v1/auth/login", json={
        "email": "wrongpass@example.com",
        "password": "WrongPass999!",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_me_authenticated(client, auth_headers):
    """Authenticated /me returns current user."""
    response = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"


@pytest.mark.asyncio
async def test_get_me_unauthenticated(client):
    """Unauthenticated /me returns 401."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client):
    """Valid refresh token returns new token pair."""
    # Register and login
    await client.post("/api/v1/auth/register", json={
        "full_name": "Refresh User",
        "email": "refresh@example.com",
        "password": "RefreshPass123!",
    })
    login_resp = await client.post("/api/v1/auth/login", json={
        "email": "refresh@example.com",
        "password": "RefreshPass123!",
    })
    refresh_token = login_resp.json()["refresh_token"]

    response = await client.post("/api/v1/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["refresh_token"] != refresh_token  # New token issued


@pytest.mark.asyncio
async def test_refresh_token_reuse_revokes_family(client):
    """Reusing an old refresh token revokes all sessions (token family rotation)."""
    await client.post("/api/v1/auth/register", json={
        "full_name": "Family User",
        "email": "family@example.com",
        "password": "FamilyPass123!",
    })
    login_resp = await client.post("/api/v1/auth/login", json={
        "email": "family@example.com",
        "password": "FamilyPass123!",
    })
    old_refresh = login_resp.json()["refresh_token"]

    # Use the refresh token once
    await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})

    # Reuse the old token — should be rejected
    response = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_logout(client):
    """Logout revokes the refresh token."""
    await client.post("/api/v1/auth/register", json={
        "full_name": "Logout User",
        "email": "logout@example.com",
        "password": "LogoutPass123!",
    })
    login_resp = await client.post("/api/v1/auth/login", json={
        "email": "logout@example.com",
        "password": "LogoutPass123!",
    })
    refresh_token = login_resp.json()["refresh_token"]

    logout_resp = await client.post("/api/v1/auth/logout", json={"refresh_token": refresh_token})
    assert logout_resp.status_code == 200

    # Refresh after logout should fail
    response = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_otp_send_rate_limit(client, mock_redis):
    """OTP rate limit: 4th request in an hour returns 429."""
    with patch("services.notification_service.send_sms", AsyncMock(return_value=True)):
        for i in range(3):
            resp = await client.post("/api/v1/auth/otp/send", json={
                "target": "+15005550006",
                "purpose": "phone_verify",
            })
            assert resp.status_code == 200

        # 4th request should be rate-limited
        resp = await client.post("/api/v1/auth/otp/send", json={
            "target": "+15005550006",
            "purpose": "phone_verify",
        })
        assert resp.status_code == 429
