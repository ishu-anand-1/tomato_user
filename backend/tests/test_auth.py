from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_and_me(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Customer",
            "role": "CUSTOMER",
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()
    assert data["user"]["role"] == "CUSTOMER"
    assert "access_token" in data
    assert "tomato_refresh_token" in reg.cookies

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    login = await client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "alice@example.com"


@pytest.mark.asyncio
async def test_public_registration_rejects_admin_role(client: AsyncClient) -> None:
    res = await client.post(
        "/api/auth/register",
        json={
            "email": "hacker@example.com",
            "password": "StrongPassword123!",
            "full_name": "Fake Admin",
            "role": "ADMIN",
        },
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_invalid_jwt_returns_standard_error_envelope(client: AsyncClient) -> None:
    res = await client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-jwt"})
    assert res.status_code == 401
    body = res.json()
    assert "error" in body
    assert body["error"]["code"] == "INVALID_TOKEN"
    assert "request_id" in body["error"]


@pytest.mark.asyncio
async def test_refresh_token_rotation_and_logout(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/auth/register",
        json={
            "email": "bob@example.com",
            "password": "StrongPassword123!",
            "full_name": "Bob Rider",
            "role": "RIDER",
        },
    )
    assert reg.status_code == 201
    old_refresh = reg.cookies.get("tomato_refresh_token")
    assert old_refresh

    ref = await client.post("/api/auth/refresh")
    assert ref.status_code == 200
    new_refresh = ref.cookies.get("tomato_refresh_token")
    assert new_refresh and new_refresh != old_refresh

    out = await client.post("/api/auth/logout")
    assert out.status_code == 200
